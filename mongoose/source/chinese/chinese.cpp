// Simplified Chinese text for an ANSI build of the engine.
//
// XIII's strings are bytes and its fonts are indexed by byte, so every character outside ASCII is
// carried as a pair: lead 0x80-0xBF, then trail 0xC0-0xFF (see tools/cnencoding.py). Glyph i is
// lead 0x80 + i / 64 and trail 0xC0 + i % 64. Two engine functions see every glyph:
//
//   CharSize    Engine.dll, not exported. Metrics of one byte: AL = char, ECX = UFont*, then two
//               stack out pointers (width, height), caller cleans. Behind WrappedPrint,
//               WrapStringToArray, ClippedStrLen and Canvas.TextSize.
//   DrawString  Engine.dll, not exported. cdecl (UCanvas*, UFont*, X, Y, Text, FColor, bClip,
//               bAmpersand), returns the pen advance. Behind WrappedPrint, ClippedPrint and
//               Canvas.DrawTextClipped.
//
// CharSize gives a lead byte the whole glyph and a trail byte nothing, so the engine's own
// measuring and wrapping work unchanged: its wrap records a break after every byte until it sees a
// space, and only a lead byte can overflow, so a line never ends between the two bytes.
// DrawString splits the string into ASCII runs, which the original draws, and glyphs, drawn here
// from the atlases in XIIIChinese.u through the same FCanvasUtil the original uses. hudscale wraps
// this hook, so glyph quads get the interface scale the same way the font's own quads do.
//
// Line breaks: the HUD scripts wrap by cutting at spaces, so the build puts a space after every
// glyph where a line may end (tools/cnencoding.py). A space that directly follows a glyph has no
// width and is not drawn. CharSize sees one byte at a time, but every caller measures a string
// front to back, so it remembers the byte before. Lead 0xBF is not a glyph block: 0xBF 0xC0 is a
// narrow blank the build uses where the translation itself leaves a gap after a glyph.

#define WIN32_LEAN_AND_MEAN
#include <Windows.h>
#include <safetyhook.hpp>
#include "Hooking.Patterns.h"
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <mutex>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>

import common;
import logging;

namespace
{
    // Start of the engine's DrawString, kept for hudscale: once this module has hooked it, the
    // function's first bytes are a jump and hudscale's byte pattern no longer finds it.
    void* pDrawStringTarget = nullptr;

    constexpr uint8_t nLead0 = 0x80;
    constexpr uint8_t nTrail0 = 0xC0;
    constexpr int nSpan = 64;
    constexpr uint8_t nLeadMarks = 0xBF;
    // Glyph pitch in 1/64 of the line height: the glyph is drawn 50/64 tall, so 56 leaves a small gap.
    constexpr int nPitch = 56;
    constexpr int nThinPitch = 16;
    uint8_t nPrevMeasured = 0;

    // UCanvas, from UCanvas::WrappedPrint and the original DrawString.
    constexpr auto nOffsetSpaceX = 0x2C;
    constexpr auto nOffsetOrgX = 0x34;
    constexpr auto nOffsetOrgY = 0x38;
    constexpr auto nOffsetClipX = 0x3C;
    constexpr auto nOffsetClipY = 0x40;

    // UFont: CharactersPerPage, then TArray<FFontPage> Pages. FFontPage is 16 bytes, UTexture*
    // then TArray<FFontCharacter>; FFontCharacter is StartU, StartV, USize, VSize.
    constexpr auto nOffsetCharsPerPage = 0x28;
    constexpr auto nOffsetPages = 0x2C;

    // TArray<FCanvasUtil> the original DrawString draws through, one per font page, 0xA00 each.
    constexpr auto nCanvasUtilSize = 0xA00;

    struct FArray
    {
        uint8_t* pData;
        int32_t nNum;
        int32_t nMax;
    };

    using CharSize_t = void(*)();  // custom convention, only reached through the thunk below
    using DrawString_t = int(__cdecl*)(uint8_t*, uint8_t*, int, int, const char*, uint32_t, int, int);
    using UtilDrawTile_t = void(__thiscall*)(void*, float, float, float, float, float, float, float, float, float, void*, uint32_t);
    using UtilFlush_t = void(__thiscall*)(void*);
    using StaticClass_t = void*(__cdecl*)();
    using StaticLoadObject_t = void*(__cdecl*)(void*, void*, const char*, const char*, uint32_t, void*);
    using AddToRoot_t = void(__thiscall*)(void*);

    SafetyHookInline shCharSize{};
    SafetyHookInline shDrawString{};

    void* pOrigCharSize = nullptr;
    UtilDrawTile_t pUtilDrawTile = nullptr;
    UtilFlush_t pUtilFlush = nullptr;
    StaticClass_t pTextureClass = nullptr;
    StaticLoadObject_t pStaticLoadObject = nullptr;
    AddToRoot_t pAddToRoot = nullptr;
    FArray* pCanvasUtils = nullptr;

    struct GlyphSet
    {
        uint32_t nCount = 0;
        uint32_t nCell = 0;
        uint32_t nColumns = 0;
        uint32_t nPerTexture = 0;
        uint32_t nTextures = 0;
        uint32_t nTextureSize = 0;
        std::vector<uint32_t> aCodepoints;
        std::unordered_map<uint32_t, uint32_t> mIndex;
    } glyphs;

    std::vector<void*> aTextures;
    bool bTexturesTried = false;
    DWORD nMainThread = 0;
    bool bReady = false;

    std::unordered_map<std::string, std::string> mMenu;
    std::mutex menuMutex;

    std::filesystem::path PluginDir()
    {
        HMODULE hSelf = nullptr;
        GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
            reinterpret_cast<LPCWSTR>(&PluginDir), &hSelf);
        wchar_t szPath[MAX_PATH]{};
        GetModuleFileNameW(hSelf, szPath, MAX_PATH);
        return std::filesystem::path(szPath).parent_path() / L"XIIIChinese";
    }

    bool LoadGlyphs()
    {
        std::ifstream file(PluginDir() / L"glyphs.dat", std::ios::binary);
        if (!file)
            return false;

        char magic[4]{};
        file.read(magic, 4);
        if (std::memcmp(magic, "XCN1", 4) != 0)
            return false;

        uint32_t header[6]{};
        file.read(reinterpret_cast<char*>(header), sizeof(header));
        glyphs.nCount = header[0];
        glyphs.nCell = header[1];
        glyphs.nColumns = header[2];
        glyphs.nPerTexture = header[3];
        glyphs.nTextures = header[4];
        glyphs.nTextureSize = header[5];

        if (!file || glyphs.nCount == 0 || glyphs.nCount > nSpan * nSpan || glyphs.nColumns == 0 || glyphs.nPerTexture == 0)
            return false;

        glyphs.aCodepoints.resize(glyphs.nCount);
        for (uint32_t i = 0; i < glyphs.nCount; i++)
        {
            uint32_t nCode = 0;
            uint8_t nAdvance = 0;
            file.read(reinterpret_cast<char*>(&nCode), 4);
            file.read(reinterpret_cast<char*>(&nAdvance), 1);
            glyphs.aCodepoints[i] = nCode;
            glyphs.mIndex.emplace(nCode, i);
        }

        return static_cast<bool>(file);
    }

    // UTF-8 to the engine's pairs; characters without a glyph become '?'.
    std::string Encode(const std::string& sUtf8)
    {
        std::string out;
        for (size_t i = 0; i < sUtf8.size();)
        {
            const auto c = static_cast<uint8_t>(sUtf8[i]);
            uint32_t nCode = 0;
            int nLength = 1;

            if (c < 0x80) { nCode = c; }
            else if ((c & 0xE0) == 0xC0) { nCode = c & 0x1F; nLength = 2; }
            else if ((c & 0xF0) == 0xE0) { nCode = c & 0x0F; nLength = 3; }
            else { nCode = c & 0x07; nLength = 4; }

            for (int k = 1; k < nLength && i + k < sUtf8.size(); k++)
                nCode = (nCode << 6) | (static_cast<uint8_t>(sUtf8[i + k]) & 0x3F);

            i += nLength;

            if (nCode < 0x80)
            {
                out.push_back(static_cast<char>(nCode));
                continue;
            }

            if (nCode == 0x2005)
            {
                out.push_back(static_cast<char>(nLeadMarks));
                out.push_back(static_cast<char>(nTrail0));
                continue;
            }

            auto it = glyphs.mIndex.find(nCode);
            if (it == glyphs.mIndex.end())
            {
                out.push_back('?');
                continue;
            }

            out.push_back(static_cast<char>(nLead0 + it->second / nSpan));
            out.push_back(static_cast<char>(nTrail0 + it->second % nSpan));
        }
        return out;
    }

    void LoadMenu()
    {
        std::ifstream file(PluginDir() / L"menu.txt", std::ios::binary);
        std::string line;
        while (std::getline(file, line))
        {
            if (!line.empty() && line.back() == '\r')
                line.pop_back();
            if (line.size() >= 3 && static_cast<uint8_t>(line[0]) == 0xEF)
                line.erase(0, 3);
            const auto nTab = line.find('\t');
            if (line.empty() || line[0] == '#' || nTab == std::string::npos)
                continue;
            mMenu[line.substr(0, nTab)] = Encode(line.substr(nTab + 1));
        }
        LogInfo("Chinese: {} menu strings", mMenu.size());
    }

    // Level names in save slot captions. The save keeps the English name, because the story menus
    // compare it against English literals to tell how far the player got, so it is only swapped
    // on screen: "Winslow Bank 2  1:56 12/17/2026" draws as the Chinese name, the number and the
    // date. Longest name first, so "Cable car station" wins over "Cable car".
    std::vector<std::pair<std::string, std::string>> aSaveNames;

    void LoadSaveNames()
    {
        std::ifstream file(PluginDir() / L"savenames.txt", std::ios::binary);
        std::string line;
        while (std::getline(file, line))
        {
            if (!line.empty() && line.back() == '\r')
                line.pop_back();
            if (line.size() >= 3 && static_cast<uint8_t>(line[0]) == 0xEF)
                line.erase(0, 3);
            const auto nTab = line.find('\t');
            if (line.empty() || line[0] == '#' || nTab == std::string::npos)
                continue;
            auto sZh = Encode(line.substr(nTab + 1));
            while (!sZh.empty() && sZh.back() == ' ')
                sZh.pop_back();
            aSaveNames.emplace_back(line.substr(0, nTab), sZh);
        }
        std::sort(aSaveNames.begin(), aSaveNames.end(),
            [](const auto& a, const auto& b) { return a.first.size() > b.first.size(); });
        LogInfo("Chinese: {} save names", aSaveNames.size());
    }

    // Character names the HUD prints from Pawn.PawnName: the boss bar, and "Jones (100%)" when the
    // crosshair rests on a boss or ally. Dialogue looks speakers up by that same English name, so it
    // can only change on screen.
    std::unordered_map<std::string, std::string> aPawnNames;

    void LoadPawnNames()
    {
        std::ifstream file(PluginDir() / L"pawnnames.txt", std::ios::binary);
        std::string line;
        while (std::getline(file, line))
        {
            if (!line.empty() && line.back() == '\r')
                line.pop_back();
            if (line.size() >= 3 && static_cast<uint8_t>(line[0]) == 0xEF)
                line.erase(0, 3);
            const auto nTab = line.find('\t');
            if (line.empty() || line[0] == '#' || nTab == std::string::npos)
                continue;
            auto sZh = Encode(line.substr(nTab + 1));
            while (!sZh.empty() && sZh.back() == ' ')
                sZh.pop_back();
            aPawnNames.emplace(line.substr(0, nTab), sZh);
        }
        LogInfo("Chinese: {} character names", aPawnNames.size());
    }

    // "Name" or "Name (NN%)" with the name in Chinese, or empty.
    std::string TranslatePawnName(const char* szText)
    {
        if (aPawnNames.empty() || !szText[0] || static_cast<uint8_t>(szText[0]) >= nLead0)
            return {};
        const std::string_view text(szText);
        // The sniper scope's "zoom x2.50", a literal in XIIIWeapon.DrawZoomedCrosshair.
        if (text.starts_with("zoom x"))
        {
            const auto it = aPawnNames.find("zoom");
            if (it == aPawnNames.end())
                return {};
            return it->second + "\xBF\xC0" + std::string(text.substr(5));
        }
        auto nName = text.size();
        if (text.size() > 4 && text.back() == ')' && text[text.size() - 2] == '%')
        {
            const auto nOpen = text.rfind(" (");
            if (nOpen == std::string_view::npos)
                return {};
            for (auto i = nOpen + 2; i < text.size() - 2; i++)
                if (text[i] < '0' || text[i] > '9')
                    return {};
            nName = nOpen;
        }
        const auto it = aPawnNames.find(std::string(text.substr(0, nName)));
        if (it == aPawnNames.end())
            return {};
        auto out = it->second;
        if (nName < text.size())
        {
            // A space right after a glyph has no width: a narrow blank before the bracket.
            out += "\xBF\xC0";
            out += text.substr(nName + 1);
        }
        return out;
    }

    // The caption with its level name in Chinese, or empty when it holds none.
    std::string TranslateSaveName(const char* szText)
    {
        const std::string_view text(szText);
        auto TryAt = [&](size_t nStart) -> std::string
        {
            for (const auto& [en, zh] : aSaveNames)
            {
                if (text.compare(nStart, en.size(), en) != 0)
                    continue;
                auto i = nStart + en.size();
                // An optional number: " 2", "-1".
                auto j = i;
                if (j < text.size() && (text[j] == ' ' || text[j] == '-'))
                    j++;
                auto k = j;
                while (k < text.size() && text[k] >= '0' && text[k] <= '9')
                    k++;
                if (k > j)
                    i = k;
                // Then the end, or the gap before the time.
                const auto bEnd = i == text.size() || (i + 1 == text.size() && text[i] == ' ');
                if (!bEnd && text.compare(i, 2, "  ") != 0)
                    continue;

                std::string out(text.substr(0, nStart));
                out += zh;
                auto rest = text.substr(nStart + en.size());
                // A space right after a glyph has no width: give the number a narrow blank.
                if (!rest.empty() && rest[0] == ' ')
                {
                    out += "\xBF\xC0";
                    rest.remove_prefix(1);
                }
                out += rest;
                return out;
            }
            return {};
        };

        if (aSaveNames.empty() || !szText[0] || static_cast<uint8_t>(szText[0]) >= nLead0)
            return {};
        if (auto s = TryAt(0); !s.empty())
            return s;
        // The quick save slot: "QS : name  time".
        if (auto n = text.find(": "); n != std::string_view::npos && n < 8)
            return TryAt(n + 2);
        return {};
    }

    bool LoadTextures()
    {
        if (bTexturesTried)
            return !aTextures.empty();

        // The loading screen animates on its own thread; package loads stay on the game thread.
        if (GetCurrentThreadId() != nMainThread)
            return false;

        bTexturesTried = true;

        auto pClass = pTextureClass ? pTextureClass() : nullptr;
        if (!pClass || !pStaticLoadObject)
            return false;

        for (uint32_t i = 0; i < glyphs.nTextures; i++)
        {
            char szName[64]{};
            std::snprintf(szName, sizeof(szName), "XIIIChinese.Glyphs%u", i);
            auto pTexture = pStaticLoadObject(pClass, nullptr, szName, nullptr, 0, nullptr);

            if (!pTexture)
            {
                LogWarn("Chinese: {} could not be loaded, Chinese text stays invisible", szName);
                aTextures.clear();
                return false;
            }

            // Kept out of garbage collection: nothing in the game references these.
            if (pAddToRoot)
                pAddToRoot(pTexture);

            aTextures.push_back(pTexture);
        }

        LogInfo("Chinese: {} glyph textures loaded", aTextures.size());
        return true;
    }

    // Unscaled line height of a font: what CharSize reports for 'A' before hudscale scales it.
    int FontHeight(uint8_t* pFont)
    {
        const auto nPerPage = *reinterpret_cast<int32_t*>(pFont + nOffsetCharsPerPage);
        const auto& pages = *reinterpret_cast<FArray*>(pFont + nOffsetPages);

        if (nPerPage <= 0 || pages.nNum <= 0)
            return 0;

        auto Height = [&](int c) -> int
        {
            const auto nPage = c / nPerPage;
            const auto nIndex = c % nPerPage;
            if (nPage >= pages.nNum)
                return 0;
            const auto& chars = *reinterpret_cast<FArray*>(pages.pData + nPage * 16 + 4);
            if (nIndex >= chars.nNum)
                return 0;
            return *reinterpret_cast<int32_t*>(chars.pData + nIndex * 16 + 12);
        };

        for (int c : { 'A', 'M', '0', 'a' })
            if (auto h = Height(c); h > 0)
                return h;

        return 0;
    }

    // The original, called with its own convention: ECX = font, AL = char, out pointers on the stack.
    __declspec(naked) void __cdecl CallCharSize(void* /*pFont*/, int /*c*/, int* /*pW*/, int* /*pH*/)
    {
        __asm
        {
            push dword ptr [esp + 16]   // pH
            push dword ptr [esp + 16]   // pW
            mov ecx, [esp + 12]         // pFont
            mov eax, [esp + 16]         // c
            call dword ptr [pOrigCharSize]
            add esp, 8
            ret
        }
    }

    void __cdecl CharSize(void* pFont, int c, int* pW, int* pH)
    {
        c &= 0xFF;
        const auto nPrev = nPrevMeasured;
        nPrevMeasured = static_cast<uint8_t>(c);

        if (c < nLead0 || !bReady)
        {
            CallCharSize(pFont, c, pW, pH);
            if (c == ' ' && nPrev >= nTrail0 && bReady)
                *pW = 0;
            return;
        }

        if (c >= nTrail0)
        {
            *pW = 0;
            *pH = 0;
            return;
        }

        // A glyph is a square as tall as the font's line. Asking the original for 'A' brings
        // hudscale's scaling along, so measurement and drawing agree in every pass.
        int w = 0, h = 0;
        CallCharSize(pFont, 'A', &w, &h);
        if (h <= 0)
            CallCharSize(pFont, '0', &w, &h);

        *pW = (h * (c == nLeadMarks ? nThinPitch : nPitch) + 32) / 64;
        *pH = h;
    }

    __declspec(naked) void CharSizeHook()
    {
        __asm
        {
            push dword ptr [esp + 8]    // pH
            push dword ptr [esp + 8]    // pW
            movzx eax, al
            push eax
            push ecx
            call CharSize
            add esp, 16
            ret
        }
    }

    int DrawGlyph(uint8_t* pCanvas, uint8_t* pFont, int nX, int nY, uint32_t nGlyph, uint32_t nColour, int bClip)
    {
        const auto nHeight = FontHeight(pFont);
        const auto fSpaceX = *reinterpret_cast<float*>(pCanvas + nOffsetSpaceX);
        const auto nAdvance = static_cast<int>(std::lround(nHeight * nPitch / 64.0f + fSpaceX));
        // The cell is as tall as the line and wider than the pitch: centre it on the pitch.
        nX -= (nHeight * (64 - nPitch) / 64) / 2;

        if (nHeight <= 0 || nGlyph >= glyphs.nCount || !LoadTextures() || !pCanvasUtils || pCanvasUtils->nNum <= 0)
            return nAdvance;

        const auto nTexture = nGlyph / glyphs.nPerTexture;
        if (nTexture >= aTextures.size())
            return nAdvance;

        const auto nSlot = nGlyph % glyphs.nPerTexture;
        float fU1 = static_cast<float>((nSlot % glyphs.nColumns) * glyphs.nCell);
        float fV1 = static_cast<float>((nSlot / glyphs.nColumns) * glyphs.nCell);
        float fU2 = fU1 + glyphs.nCell;
        float fV2 = fV1 + glyphs.nCell;

        float fX1 = static_cast<float>(nX);
        float fY1 = static_cast<float>(nY);
        float fX2 = fX1 + nHeight;
        float fY2 = fY1 + nHeight;

        if (bClip)
        {
            const auto fClipX = *reinterpret_cast<float*>(pCanvas + nOffsetClipX);
            const auto fClipY = *reinterpret_cast<float*>(pCanvas + nOffsetClipY);

            if (fX2 <= 0.0f || fY2 <= 0.0f || fX1 >= fClipX || fY1 >= fClipY)
                return nAdvance;

            const auto fScale = glyphs.nCell / static_cast<float>(nHeight);
            if (fX1 < 0.0f) { fU1 -= fX1 * fScale; fX1 = 0.0f; }
            if (fY1 < 0.0f) { fV1 -= fY1 * fScale; fY1 = 0.0f; }
            if (fX2 > fClipX) { fU2 -= (fX2 - fClipX) * fScale; fX2 = fClipX; }
            if (fY2 > fClipY) { fV2 -= (fY2 - fClipY) * fScale; fY2 = fClipY; }
        }

        const auto fOrgX = *reinterpret_cast<float*>(pCanvas + nOffsetOrgX);
        const auto fOrgY = *reinterpret_cast<float*>(pCanvas + nOffsetOrgY);

        auto pUtil = pCanvasUtils->pData;
        pUtilDrawTile(pUtil, fX1 + fOrgX, fY1 + fOrgY, fX2 + fOrgX, fY2 + fOrgY, fU1, fV1, fU2, fV2, 0.0f,
            aTextures[nTexture], nColour);
        pUtilFlush(pUtil);

        return nAdvance;
    }

    int __cdecl DrawString(uint8_t* pCanvas, uint8_t* pFont, int nX, int nY, const char* szText, uint32_t nColour,
        int bClip, int bAmpersand)
    {
        auto Original = [&](int x, const char* s)
        {
            return shDrawString.ccall<int>(pCanvas, pFont, x, nY, s, nColour, bClip, bAmpersand);
        };

        if (!bReady || !pCanvas || !pFont || !szText)
            return Original(nX, szText);

        if (auto sName = TranslatePawnName(szText); !sName.empty())
            return DrawString(pCanvas, pFont, nX, nY, sName.c_str(), nColour, bClip, bAmpersand);

        // A save slot caption: draw its level name in Chinese, centred where the English was.
        if (auto sSave = TranslateSaveName(szText); !sSave.empty())
        {
            auto Measure = [&](const std::string& s)
            {
                const auto nKeep = nPrevMeasured;
                nPrevMeasured = 0;
                int nTotal = 0;
                for (auto c : s)
                {
                    int w = 0, h = 0;
                    CharSize(pFont, static_cast<uint8_t>(c), &w, &h);
                    nTotal += w;
                }
                nPrevMeasured = nKeep;
                return nTotal;
            };
            // CharSize answers in scaled pixels, DrawString places in unscaled ones.
            int w = 0, h = 0;
            CallCharSize(pFont, 'A', &w, &h);
            const auto nBase = FontHeight(pFont);
            const float fScale = (nBase > 0 && h > 0) ? static_cast<float>(h) / nBase : 1.0f;
            const auto nShift = static_cast<int>(std::lround((Measure(szText) - Measure(sSave)) / 2.0f / fScale));
            return DrawString(pCanvas, pFont, nX + nShift, nY, sSave.c_str(), nColour, bClip, bAmpersand) + nShift;
        }

        auto pText = reinterpret_cast<const uint8_t*>(szText);
        bool bWide = false;
        for (auto p = pText; *p; p++)
        {
            if (*p >= nLead0)
            {
                bWide = true;
                break;
            }
        }

        if (!bWide)
            return Original(nX, szText);

        std::string run;
        int nPen = 0;
        bool bAfterGlyph = false;

        for (size_t i = 0; pText[i];)
        {
            // A break space after a glyph: no width, nothing to draw.
            if (bAfterGlyph && pText[i] == ' ')
                i++;
            bAfterGlyph = false;

            run.clear();
            while (pText[i] && pText[i] < nLead0)
                run.push_back(static_cast<char>(pText[i++]));

            if (!run.empty())
                nPen += Original(nX + nPen, run.c_str());

            if (!pText[i])
                break;

            const auto nLead = pText[i];
            const auto nTrail = pText[i + 1];

            if (nLead == nLeadMarks && nTrail >= nTrail0)
            {
                const auto nHeight = FontHeight(pFont);
                nPen += static_cast<int>(std::lround(nHeight * nThinPitch / 64.0f));
                bAfterGlyph = true;
                i += 2;
            }
            else if (nLead < nTrail0 && nTrail >= nTrail0)
            {
                // An empty run lets the original size and initialise its canvas utilities for this
                // canvas, which the glyph quads then go through.
                Original(nX + nPen, "");
                const auto nGlyph = (nLead - nLead0) * nSpan + (nTrail - nTrail0);
                nPen += DrawGlyph(pCanvas, pFont, nX + nPen, nY, nGlyph, nColour, bClip);
                bAfterGlyph = true;
                i += 2;
            }
            else
            {
                // A pair cut in two by script string slicing: skip the stray byte.
                i += 1;
            }
        }

        return nPen;
    }

    void InitEngine()
    {
        if (!LoadGlyphs())
        {
            LogWarn("Chinese: XIIIChinese\\glyphs.dat missing or invalid, Chinese text is off");
            return;
        }

        LoadMenu();
        LoadSaveNames();
        LoadPawnNames();
        nMainThread = GetCurrentThreadId();

        auto hCore = GetModuleHandleW(L"Core.dll");
        auto hEngine = GetModuleHandleW(L"Engine.dll");
        if (!hCore || !hEngine)
            return;

        pUtilDrawTile = reinterpret_cast<UtilDrawTile_t>(GetProcAddress(hEngine, "?DrawTile@FCanvasUtil@@QAEXMMMMMMMMMPAVUMaterial@@VFColor@@@Z"));
        pUtilFlush = reinterpret_cast<UtilFlush_t>(GetProcAddress(hEngine, "?Flush@FCanvasUtil@@QAEXXZ"));
        pTextureClass = reinterpret_cast<StaticClass_t>(GetProcAddress(hEngine, "?StaticClass@UTexture@@SAPAVUClass@@XZ"));
        pStaticLoadObject = reinterpret_cast<StaticLoadObject_t>(GetProcAddress(hCore, "?StaticLoadObject@UObject@@SAPAV1@PAVUClass@@PAV1@PBD2KPAVUPackageMap@@@Z"));
        pAddToRoot = reinterpret_cast<AddToRoot_t>(GetProcAddress(hCore, "?AddToRoot@UObject@@QAEXXZ"));

        // PUSH EBX / PUSH EBP / MOV EBP,[ESP+0x10] / MOV EBX,ECX / MOV ECX,[ESP+0xC] / MOV [ECX],0
        auto patternCharSize = hook::module_pattern(hEngine, "53 55 8B 6C 24 10 8B D9 8B 4C 24 0C C7 01 00 00 00 00");
        // SUB ESP,0x48 / PUSH EBX / PUSH EBP / MOV EBP,[ESP+0x58] / PUSH ESI / LEA EBX,[EBP+0x2C]
        auto patternDrawString = hook::module_pattern(hEngine, "83 EC 48 53 55 8B 6C 24 58 56 8D 5D 2C 57 8B CB");
        // The canvas utility setup: PUSH 0xA00 / PUSH EBX / MOV ECX,offset TArray<FCanvasUtil>
        auto patternUtils = hook::module_pattern(hEngine, "68 00 0A 00 00 53 B9 ? ? ? ? FF 15");

        if (patternCharSize.size() != 1 || patternDrawString.size() != 1 || patternUtils.size() != 1 || !pUtilDrawTile
            || !pUtilFlush || !pTextureClass || !pStaticLoadObject)
        {
            LogWarn("Chinese: the text path of this Engine.dll was not recognised, Chinese text is off");
            return;
        }

        pCanvasUtils = *patternUtils.get_first<FArray*>(7);

        shCharSize = safetyhook::create_inline(patternCharSize.get_first(0), reinterpret_cast<void*>(&CharSizeHook));
        shDrawString = safetyhook::create_inline(patternDrawString.get_first(0), reinterpret_cast<void*>(&DrawString));

        if (!shCharSize || !shDrawString)
        {
            LogWarn("Chinese: hooking the text path failed, Chinese text is off");
            shCharSize = {};
            shDrawString = {};
            return;
        }

        pOrigCharSize = shCharSize.original<void*>();
        pDrawStringTarget = patternDrawString.get_first(0);
        bReady = true;
        LogInfo("Chinese: {} glyphs in {} textures, text path hooked", glyphs.nCount, glyphs.nTextures);
    }

    class Chinese
    {
    public:
        Chinese()
        {
            // Ahead of hudscale, which then wraps this DrawString with its scaling.
            MongooseFix::onEngineInitEvent().add([]() { InitEngine(); }, 50);
        }
    } chinese;
}

// Where hudscale should hook DrawString when its pattern no longer matches (see above).
void* CnDrawStringTarget()
{
    return pDrawStringTarget;
}

// The Mongoose menu's own labels: the English text in, the engine's encoded Chinese out.
const char* CnTranslate(const char* szText)
{
    if (!szText || mMenu.empty())
        return szText;

    std::scoped_lock lock(menuMutex);
    auto it = mMenu.find(szText);
    return it == mMenu.end() ? szText : it->second.c_str();
}

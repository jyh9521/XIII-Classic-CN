// Chinese subtitles for the Bink movies.
//
// WinDrv.dll plays the movies through binkw32.dll: BinkOpen, then every frame BinkDoFrame and
// BinkCopyToBuffer into a locked 1024x512 RGB565 texture (flags 0xF000000A), which D3DDrv then
// stretches over the screen. The import slots of BinkOpen, BinkClose and BinkCopyToBuffer in
// WinDrv are pointed here: opening a movie looks up its cues by file name, and after each copy
// the cue for the current frame is blended into the frame the game is about to show. The movie
// files stay untouched.
//
// system/plugins/XIIIChinese/subtitles.dat (tools/build_subtitles.py), little endian:
//   "XSB1", u32 movies; per movie: u8 name length, name (lower case, no extension), u32 cues;
//   per cue: u32 start ms, u32 end ms, u16 x, u16 y, u16 w, u16 h (in movie pixels),
//   w*h bytes of text coverage, w*h bytes of outline coverage.

#define WIN32_LEAN_AND_MEAN
#include <Windows.h>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <mutex>
#include <string>
#include <unordered_map>
#include <vector>

import common;
import logging;

namespace
{
    struct Cue
    {
        uint32_t nStart = 0;
        uint32_t nEnd = 0;
        uint16_t nX = 0, nY = 0, nW = 0, nH = 0;
        std::vector<uint8_t> aText;
        std::vector<uint8_t> aOutline;
    };

    // HBINK: Width, Height, Frames, FrameNum (1 based), LastFrameNum, FrameRate, FrameRateDiv.
    constexpr auto nOffsetWidth = 0x00;
    constexpr auto nOffsetHeight = 0x04;
    constexpr auto nOffsetFrameNum = 0x0C;
    constexpr auto nOffsetFrameRate = 0x14;
    constexpr auto nOffsetFrameRateDiv = 0x18;

    constexpr uint32_t nSurfaceMask = 0x0F;
    constexpr uint32_t nSurface32 = 3;
    constexpr uint32_t nSurface565 = 10;

    using BinkOpen_t = void*(__stdcall*)(const char*, uint32_t);
    using BinkClose_t = void(__stdcall*)(void*);
    using BinkCopyToBuffer_t = int(__stdcall*)(void*, void*, int, uint32_t, uint32_t, uint32_t, uint32_t);

    BinkOpen_t pBinkOpen = nullptr;
    BinkClose_t pBinkClose = nullptr;
    BinkCopyToBuffer_t pBinkCopyToBuffer = nullptr;

    std::unordered_map<std::string, std::vector<Cue>> mMovies;
    std::unordered_map<void*, const std::vector<Cue>*> mOpen;
    std::mutex openMutex;

    std::filesystem::path DataPath()
    {
        HMODULE hSelf = nullptr;
        GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
            reinterpret_cast<LPCWSTR>(&DataPath), &hSelf);
        wchar_t szPath[MAX_PATH]{};
        GetModuleFileNameW(hSelf, szPath, MAX_PATH);
        return std::filesystem::path(szPath).parent_path() / L"XIIIChinese" / L"subtitles.dat";
    }

    bool Load()
    {
        std::ifstream file(DataPath(), std::ios::binary);
        if (!file)
            return false;

        char magic[4]{};
        uint32_t nMovies = 0;
        file.read(magic, 4);
        file.read(reinterpret_cast<char*>(&nMovies), 4);
        if (!file || std::memcmp(magic, "XSB1", 4) != 0 || nMovies > 256)
            return false;

        for (uint32_t m = 0; m < nMovies; m++)
        {
            uint8_t nLength = 0;
            file.read(reinterpret_cast<char*>(&nLength), 1);
            std::string sName(nLength, '\0');
            file.read(sName.data(), nLength);
            uint32_t nCues = 0;
            file.read(reinterpret_cast<char*>(&nCues), 4);
            if (!file || nCues > 4096)
                return false;

            auto& cues = mMovies[sName];
            cues.resize(nCues);
            for (auto& cue : cues)
            {
                file.read(reinterpret_cast<char*>(&cue.nStart), 4);
                file.read(reinterpret_cast<char*>(&cue.nEnd), 4);
                file.read(reinterpret_cast<char*>(&cue.nX), 2);
                file.read(reinterpret_cast<char*>(&cue.nY), 2);
                file.read(reinterpret_cast<char*>(&cue.nW), 2);
                file.read(reinterpret_cast<char*>(&cue.nH), 2);
                const size_t nSize = static_cast<size_t>(cue.nW) * cue.nH;
                cue.aText.resize(nSize);
                cue.aOutline.resize(nSize);
                file.read(reinterpret_cast<char*>(cue.aText.data()), nSize);
                file.read(reinterpret_cast<char*>(cue.aOutline.data()), nSize);
                if (!file)
                    return false;
            }
        }
        return true;
    }

    std::string MovieName(const char* szPath)
    {
        std::string s = szPath ? szPath : "";
        const auto nSlash = s.find_last_of("\\/");
        if (nSlash != std::string::npos)
            s.erase(0, nSlash + 1);
        const auto nDot = s.find_last_of('.');
        if (nDot != std::string::npos)
            s.erase(nDot);
        for (auto& c : s)
            c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
        return s;
    }

    void* __stdcall BinkOpenHook(const char* szName, uint32_t nFlags)
    {
        auto hBink = pBinkOpen(szName, nFlags);
        if (hBink)
        {
            auto it = mMovies.find(MovieName(szName));
            std::scoped_lock lock(openMutex);
            if (it != mMovies.end())
                mOpen[hBink] = &it->second;
            else
                mOpen.erase(hBink);
        }
        return hBink;
    }

    void __stdcall BinkCloseHook(void* hBink)
    {
        {
            std::scoped_lock lock(openMutex);
            mOpen.erase(hBink);
        }
        pBinkClose(hBink);
    }

    // Coverage a over colour c, per channel, in 0..255.
    inline uint32_t Mix(uint32_t d, uint32_t c, uint32_t a)
    {
        return (d * (255 - a) + c * a + 127) / 255;
    }

    void Blend(const Cue& cue, uint8_t* pDest, int nPitch, uint32_t nDestHeight, uint32_t nOriginX, uint32_t nOriginY,
        uint32_t nMovieW, uint32_t nMovieH, bool b565)
    {
        for (uint32_t row = 0; row < cue.nH; row++)
        {
            const auto nY = cue.nY + row;
            if (nY >= nMovieH || nOriginY + nY >= nDestHeight)
                break;

            auto pLine = pDest + static_cast<ptrdiff_t>(nOriginY + nY) * nPitch;
            for (uint32_t col = 0; col < cue.nW; col++)
            {
                const auto nX = cue.nX + col;
                if (nX >= nMovieW)
                    break;

                const auto nIndex = row * cue.nW + col;
                const uint32_t aText = cue.aText[nIndex];
                const uint32_t aEdge = cue.aOutline[nIndex];
                if (!aText && !aEdge)
                    continue;

                uint32_t r, g, b;
                uint8_t* pPixel = pLine + (nOriginX + nX) * (b565 ? 2 : 4);
                if (b565)
                {
                    const uint16_t v = *reinterpret_cast<uint16_t*>(pPixel);
                    r = ((v >> 11) & 31) * 255 / 31;
                    g = ((v >> 5) & 63) * 255 / 63;
                    b = (v & 31) * 255 / 31;
                }
                else
                {
                    b = pPixel[0];
                    g = pPixel[1];
                    r = pPixel[2];
                }

                // Dark rim first, then the white letters.
                r = Mix(Mix(r, 0, aEdge), 255, aText);
                g = Mix(Mix(g, 0, aEdge), 255, aText);
                b = Mix(Mix(b, 0, aEdge), 255, aText);

                if (b565)
                    *reinterpret_cast<uint16_t*>(pPixel) = static_cast<uint16_t>(((r * 31 / 255) << 11) | ((g * 63 / 255) << 5) | (b * 31 / 255));
                else
                {
                    pPixel[0] = static_cast<uint8_t>(b);
                    pPixel[1] = static_cast<uint8_t>(g);
                    pPixel[2] = static_cast<uint8_t>(r);
                }
            }
        }
    }

    int __stdcall BinkCopyToBufferHook(void* hBink, void* pDest, int nPitch, uint32_t nDestHeight, uint32_t nX, uint32_t nY,
        uint32_t nFlags)
    {
        const auto nResult = pBinkCopyToBuffer(hBink, pDest, nPitch, nDestHeight, nX, nY, nFlags);

        const std::vector<Cue>* pCues = nullptr;
        {
            std::scoped_lock lock(openMutex);
            auto it = mOpen.find(hBink);
            if (it != mOpen.end())
                pCues = it->second;
        }

        const auto nSurface = nFlags & nSurfaceMask;
        if (!pCues || !pDest || !hBink || (nSurface != nSurface565 && nSurface != nSurface32))
            return nResult;

        auto pBink = static_cast<uint8_t*>(hBink);
        const auto nFrame = *reinterpret_cast<uint32_t*>(pBink + nOffsetFrameNum);
        const auto nRate = *reinterpret_cast<uint32_t*>(pBink + nOffsetFrameRate);
        const auto nDiv = *reinterpret_cast<uint32_t*>(pBink + nOffsetFrameRateDiv);
        if (nRate == 0 || nFrame == 0)
            return nResult;

        const auto nMs = static_cast<uint32_t>(static_cast<uint64_t>(nFrame - 1) * nDiv * 1000 / nRate);
        const auto nMovieW = *reinterpret_cast<uint32_t*>(pBink + nOffsetWidth);
        const auto nMovieH = *reinterpret_cast<uint32_t*>(pBink + nOffsetHeight);

        for (const auto& cue : *pCues)
        {
            if (nMs >= cue.nStart && nMs < cue.nEnd)
                Blend(cue, static_cast<uint8_t*>(pDest), nPitch, nDestHeight, nX, nY, nMovieW, nMovieH, nSurface == nSurface565);
        }
        return nResult;
    }

    // The slot in hModule's import table that holds szFunction from szDll.
    void** ImportSlot(HMODULE hModule, const char* szDll, const char* szFunction)
    {
        auto pBase = reinterpret_cast<uint8_t*>(hModule);
        auto pDos = reinterpret_cast<IMAGE_DOS_HEADER*>(pBase);
        auto pNt = reinterpret_cast<IMAGE_NT_HEADERS*>(pBase + pDos->e_lfanew);
        const auto& dir = pNt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
        if (!dir.VirtualAddress)
            return nullptr;

        for (auto pDesc = reinterpret_cast<IMAGE_IMPORT_DESCRIPTOR*>(pBase + dir.VirtualAddress); pDesc->Name; pDesc++)
        {
            if (_stricmp(reinterpret_cast<char*>(pBase + pDesc->Name), szDll) != 0 || !pDesc->OriginalFirstThunk)
                continue;

            auto pNames = reinterpret_cast<IMAGE_THUNK_DATA*>(pBase + pDesc->OriginalFirstThunk);
            auto pSlots = reinterpret_cast<IMAGE_THUNK_DATA*>(pBase + pDesc->FirstThunk);
            for (; pNames->u1.AddressOfData; pNames++, pSlots++)
            {
                if (IMAGE_SNAP_BY_ORDINAL(pNames->u1.Ordinal))
                    continue;
                auto pName = reinterpret_cast<IMAGE_IMPORT_BY_NAME*>(pBase + pNames->u1.AddressOfData);
                if (std::strcmp(reinterpret_cast<char*>(pName->Name), szFunction) == 0)
                    return reinterpret_cast<void**>(&pSlots->u1.Function);
            }
        }
        return nullptr;
    }

    template <typename T>
    bool Redirect(HMODULE hModule, const char* szFunction, void* pHook, T& pOriginal)
    {
        auto pSlot = ImportSlot(hModule, "binkw32.dll", szFunction);
        if (!pSlot)
            return false;

        pOriginal = reinterpret_cast<T>(*pSlot);
        DWORD nOld = 0;
        VirtualProtect(pSlot, sizeof(void*), PAGE_READWRITE, &nOld);
        *pSlot = pHook;
        VirtualProtect(pSlot, sizeof(void*), nOld, &nOld);
        return true;
    }

    void Init()
    {
        if (!Load())
        {
            LogInfo("Subtitles: none loaded");
            return;
        }

        auto hWinDrv = GetModuleHandleW(L"WinDrv.dll");
        if (!hWinDrv || !Redirect(hWinDrv, "_BinkOpen@8", reinterpret_cast<void*>(&BinkOpenHook), pBinkOpen)
            || !Redirect(hWinDrv, "_BinkClose@4", reinterpret_cast<void*>(&BinkCloseHook), pBinkClose)
            || !Redirect(hWinDrv, "_BinkCopyToBuffer@28", reinterpret_cast<void*>(&BinkCopyToBufferHook), pBinkCopyToBuffer))
        {
            LogWarn("Subtitles: the movie player of this WinDrv.dll was not recognised, subtitles are off");
            return;
        }

        size_t nCues = 0;
        for (const auto& [name, cues] : mMovies)
            nCues += cues.size();
        LogInfo("Subtitles: {} cues for {} movies", nCues, mMovies.size());
    }

    class Subtitles
    {
    public:
        Subtitles()
        {
            MongooseFix::onWinDrvInitEvent() += []() { Init(); };
        }
    } subtitles;
}

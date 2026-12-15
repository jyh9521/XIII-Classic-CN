#define WIN32_LEAN_AND_MEAN
#include <Windows.h>
#include <mutex>

import common;
import settings;
import logging;
import display;
import aniso;
import msaa;
import crtgamma;
import dx9;
import internalres;
import fov;
import maxfps;
import fpsfixes;
import rawmouse;
import controller;
import comicpanels;
import crashdump;
import blurfix;
import menuscale;
import mongoosemenu;
import hudscale;
import fmv;
import introskip;
import exitfix;
import cheats;

void Init()
{
    CSettings::ReadIniSettings();
    MongooseFix::onStartupPromptEvent().executeAll();
    MongooseFix::onInitEvent().executeAll();
}

// The game declares no DPI awareness, so under any Windows display scaling other than 100% it is
// given scaled coordinates while the display code sizes the window and back buffer from the real
// monitor mode, and Windows stretches the result again: at 125% a fifth of the frame is cut off,
// at 200% only the top-left quarter shows. Per-monitor awareness (v2) puts every coordinate in
// physical pixels on every monitor, whatever its scale, so nothing here depends on the factor.
// The plugin is loaded with WinDrv.dll, which creates the game window afterwards.
static void DeclareDpiAware()
{
    using SetContext_t = BOOL(WINAPI*)(HANDLE);
    if (auto hUser = GetModuleHandleW(L"user32.dll"))
    {
        if (auto pSetContext = reinterpret_cast<SetContext_t>(GetProcAddress(hUser, "SetProcessDpiAwarenessContext")))
        {
            // DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2
            if (pSetContext(reinterpret_cast<HANDLE>(static_cast<intptr_t>(-4))))
                return;
        }
        // Windows 8.1 and older, or awareness already fixed by a compatibility setting
        SetProcessDPIAware();
    }
}

extern "C"
{
    void __declspec(dllexport) InitializeASI()
    {
        std::call_once(CallbackHandler::flag, []()
        {
            DeclareDpiAware();
            CallbackHandler::RegisterCallback(Init);
            CallbackHandler::RegisterCallback(L"Engine.dll", []() { MongooseFix::onEngineInitEvent().executeAll(); });
            CallbackHandler::RegisterCallback(L"D3DDrv.dll", []() { MongooseFix::onD3DDrvInitEvent().executeAll(); });
            CallbackHandler::RegisterCallback(L"GUI.dll", []() { MongooseFix::onGUIInitEvent().executeAll(); });
            CallbackHandler::RegisterCallback(L"Core.dll", []() { MongooseFix::onCoreInitEvent().executeAll(); });
            CallbackHandler::RegisterCallback(L"WinDrv.dll", []() { MongooseFix::onWinDrvInitEvent().executeAll(); });
            CallbackHandler::RegisterCallback(L"Window.dll", []() { MongooseFix::onWindowInitEvent().executeAll(); });
        });
    }
}

BOOL APIENTRY DllMain(HMODULE hModule, DWORD reason, LPVOID lpReserved)
{
    if (reason == DLL_PROCESS_ATTACH)
    {
        // Ultimate ASI Loader calls InitializeASI itself. Nothing else does.
        if (!IsUALPresent()) { InitializeASI(); }
    }
    if (reason == DLL_PROCESS_DETACH)
    {
        MongooseFix::onShutdownEvent().executeAll();
    }
    return TRUE;
}

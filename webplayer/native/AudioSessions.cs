// Core Audio interop for the metadata shown in the Windows volume mixer.
// Only render sessions owned by an individual process in this WebView2 environment qualify.
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;

namespace SoundtrackHost
{
    internal static class AudioSessions
    {
        private const string Name = "声轨 · Soundtrack";

        internal static void Update(HashSet<uint> processes, string iconPath)
        {
            Visit(processes, delegate(IAudioSessionControl2 session)
            {
                string value;
                session.GetDisplayName(out value);
                if (value != Name) session.SetDisplayName(Name, IntPtr.Zero);
                session.GetIconPath(out value);
                if (value != iconPath) session.SetIconPath(iconPath, IntPtr.Zero);
            });
        }

        internal static void Visit(HashSet<uint> processes, Action<IAudioSessionControl2> visit)
        {
            IMMDeviceEnumerator enumerator = null;
            IMMDeviceCollection devices = null;
            try
            {
                enumerator = (IMMDeviceEnumerator)new MMDeviceEnumerator();
                enumerator.EnumAudioEndpoints(0, 1, out devices); // eRender, DEVICE_STATE_ACTIVE
                uint count;
                devices.GetCount(out count);
                for (uint i = 0; i < count; i++)
                {
                    IMMDevice device = null;
                    IAudioSessionManager2 manager = null;
                    IAudioSessionEnumerator sessions = null;
                    try
                    {
                        devices.Item(i, out device);
                        Guid iid = typeof(IAudioSessionManager2).GUID;
                        device.Activate(ref iid, 23, IntPtr.Zero, out manager); // CLSCTX_ALL
                        manager.GetSessionEnumerator(out sessions);
                        int total;
                        sessions.GetCount(out total);
                        for (int j = 0; j < total; j++)
                        {
                            object raw = null;
                            try
                            {
                                sessions.GetSession(j, out raw);
                                var session = raw as IAudioSessionControl2;
                                uint pid;
                                // Nonzero also excludes AUDCLNT_S_NO_SINGLE_PROCESS.
                                if (session != null && session.GetProcessId(out pid) == 0 &&
                                    pid != 0 && processes.Contains(pid)) visit(session);
                            }
                            catch (COMException) { /* Session closed during enumeration. */ }
                            finally { Release(raw); }
                        }
                    }
                    catch (COMException) { /* Device disconnected or changed. */ }
                    finally { Release(sessions); Release(manager); Release(device); }
                }
            }
            finally { Release(devices); Release(enumerator); }
        }

        private static void Release(object obj)
        {
            if (obj != null) Marshal.ReleaseComObject(obj);
        }

        [ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")]
        private class MMDeviceEnumerator { }

        [ComImport, Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IMMDeviceEnumerator
        {
            void EnumAudioEndpoints(int flow, uint state, out IMMDeviceCollection devices);
        }

        [ComImport, Guid("0BD7A1BE-7A1A-44DB-8397-CC5392387B5E"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IMMDeviceCollection
        {
            void GetCount(out uint count);
            void Item(uint index, out IMMDevice device);
        }

        [ComImport, Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IMMDevice
        {
            void Activate(ref Guid iid, uint context, IntPtr options, out IAudioSessionManager2 manager);
        }

        // Unused methods occupy their original vtable slots in audiopolicy.h.
        [ComImport, Guid("77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IAudioSessionManager2
        {
            void GetAudioSessionControl();
            void GetSimpleAudioVolume();
            void GetSessionEnumerator(out IAudioSessionEnumerator sessions);
        }

        [ComImport, Guid("E2F5BB11-0570-40CA-ACDD-3AA01277DEE8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IAudioSessionEnumerator
        {
            void GetCount(out int count);
            void GetSession(int index, [MarshalAs(UnmanagedType.IUnknown)] out object control);
        }

        [ComImport, Guid("BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        internal interface IAudioSessionControl2
        {
            void GetState(out int state);
            void GetDisplayName([MarshalAs(UnmanagedType.LPWStr)] out string name);
            void SetDisplayName([MarshalAs(UnmanagedType.LPWStr)] string name, IntPtr context);
            void GetIconPath([MarshalAs(UnmanagedType.LPWStr)] out string path);
            void SetIconPath([MarshalAs(UnmanagedType.LPWStr)] string path, IntPtr context);
            void GetGroupingParam();
            void SetGroupingParam();
            void RegisterAudioSessionNotification();
            void UnregisterAudioSessionNotification();
            void GetSessionIdentifier();
            void GetSessionInstanceIdentifier();
            [PreserveSig] int GetProcessId(out uint pid);
        }
    }
}

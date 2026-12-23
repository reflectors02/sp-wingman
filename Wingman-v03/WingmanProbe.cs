// Wingman 0.3 - local flight data only. Compatible with the Windows Framework C# compiler.
using System;
using System.Globalization;
using System.Net;
using System.Net.Sockets;
using System.Reflection;
using System.Text;
using UnityEngine;
using BepInEx;
#if BEP6
using BepInEx.Unity.Mono;
#endif

[BepInPlugin("flightlab.wingman.probe", "Wingman Probe", "0.3.0")]
public sealed class WingmanProbe : BaseUnityPlugin
{
    UdpClient sender;
    Component craft;
    float sampleAt, searchAt, noticeAt;
    int seq;
    readonly CultureInfo inv = CultureInfo.InvariantCulture;
    void Awake()
    {
        sender = new UdpClient(AddressFamily.InterNetwork);
        Logger.LogInfo("Wingman Probe ready on loopback UDP 5563");
    }
    void Send(string line)
    {
        byte[] bytes = Encoding.ASCII.GetBytes(line);
        sender.Send(bytes, bytes.Length, new IPEndPoint(IPAddress.Loopback, 5563));
    }
    static object Read(object obj, string name)
    {
        if (obj == null) return null;
        try {
            Type t = obj.GetType();
            const BindingFlags flags = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance;
            PropertyInfo prop = t.GetProperty(name,flags);
            if (prop != null) return prop.GetValue(obj,null);
            FieldInfo field = t.GetField(name,flags);
            if (field != null) return field.GetValue(obj);
        } catch (Exception) { }
        return null;
    }
    string Num(object source, string key)
    {
        object val = Read(source,key);
        if (val == null) return "";
        try { return Convert.ToDouble(val,inv).ToString("R",inv); }
        catch (Exception) { return ""; }
    }
    static Component FindCraft()
    {
        // Prefer an identified local aircraft. A single active craft is valid for the solo trial.
        Component networkCandidate = null, solo = null;
        int count = 0, solos = 0;
        foreach (Component item in Resources.FindObjectsOfTypeAll<Component>()) {
            if (item == null || item.gameObject == null || !item.gameObject.activeInHierarchy) continue;
            string kind = item.GetType().Name;
            if (kind == "NetworkAircraftScript") {
                Component ac = Read(item,"AircraftScript") as Component;
                if (ac == null) continue;
                if (item.gameObject.name.IndexOf("LocalPlayer",StringComparison.OrdinalIgnoreCase)>=0 ||
                    true.Equals(Read(item,"IsLocalPlayer")) || true.Equals(Read(item,"isLocalPlayer"))) return ac;
                count++;
                networkCandidate = ac;
            } else if (kind == "AircraftScript") {
                solos++;
                solo = item;
            }
        }
        if (count == 1) return networkCandidate;
        return count == 0 && solos == 1 ? solo : null;
    }
    void LateUpdate()
    {
        float now = Time.realtimeSinceStartup;
        if (now < sampleAt || sender == null) return;
        sampleAt = now + 0.032f;
        try {
            if (craft != null && !craft.gameObject.activeInHierarchy) craft = null;
            if (craft == null && now >= searchAt) {
                searchAt = now + 2f;
                craft = FindCraft();
                if (craft != null) Logger.LogInfo("Wingman Probe acquired "+craft.GetType().Name);
            }
            if (craft == null || Time.timeScale == 0f) {
                if (now >= noticeAt) {
                    noticeAt = now + 1f;
                    Send(craft == null ? "WM3:WAIT" : "WM3:PAUSE");
                }
                return;
            }
            object position = Read(craft,"GlobalPosition");
            object velocity = Read(craft,"Velocity");
            object controls = Read(craft,"Controls");
            string[] row = {
                "WM3", (++seq).ToString(inv), Time.time.ToString("R",inv),
                Num(position,"x"),Num(position,"y"),Num(position,"z"),
                Num(velocity,"x"),Num(velocity,"y"),Num(velocity,"z"),
                Num(craft,"Altitude"),Num(craft,"PitchAngle"),Num(craft,"RollAngle"),
                Num(craft,"Heading"),Num(controls,"Throttle"),Num(controls,"Pitch"),
                Num(controls,"Roll"),Num(controls,"Yaw")
            };
            Send(string.Join("|",row));
        } catch (Exception ex) {
            if (now >= noticeAt) {
                noticeAt = now + 3f;
                Logger.LogWarning("Wingman Probe: "+ex.Message);
            }
        }
    }
    void OnDestroy() { if (sender != null) sender.Close(); sender = null; }
}

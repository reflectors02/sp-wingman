// Wingman 0.9 - two-plane private lobby diagnostic. Compatible with the Windows Framework C# compiler.
using System;
using System.Collections.Generic;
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

[BepInPlugin("flightlab.wingman.pair", "Wingman Pair", "0.9.0")]
public sealed class WingmanPair : BaseUnityPlugin
{
    readonly CultureInfo inv = CultureInfo.InvariantCulture;
    UdpClient socket;
    IPEndPoint peer;
    float until, nextScan, nextSample, nextNotice;
    int seq;
    Component first, second;
    string firstFlag, secondFlag, counts, mode;

    void Awake()
    {
        try {
            socket = new UdpClient(new IPEndPoint(IPAddress.Loopback,5569));
            socket.Client.Blocking = false;
            Logger.LogInfo("Wingman Pair ready on loopback UDP 5569");
        } catch (Exception ex) {
            Logger.LogWarning("Wingman Pair cannot start: "+ex.Message);
            OnDestroy();
        }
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
    static bool Active(Component item)
    {
        return item != null && item.gameObject != null && item.gameObject.activeInHierarchy;
    }

    // One flag per aircraft. A name hint is weaker evidence than a local-player property.
    static string Flag(Component item)
    {
        if (true.Equals(Read(item,"IsLocalPlayer")) || true.Equals(Read(item,"isLocalPlayer")))
            return "local";
        if (item.gameObject.name.IndexOf("LocalPlayer",StringComparison.OrdinalIgnoreCase)>=0)
            return "hint";
        return "unknown";
    }

    void Scan()
    {
        first = second = null;
        Dictionary<int,Component> planes = new Dictionary<int,Component>();
        Dictionary<int,string> flags = new Dictionary<int,string>();
        int network = 0, linked = 0;
        foreach (Component item in Resources.FindObjectsOfTypeAll<Component>()) {
            if (item == null) continue;
            string kind = item.GetType().Name;
            if ((kind != "NetworkAircraftScript" && kind != "AircraftScript") || !Active(item)) continue;
            if (kind == "AircraftScript") {
                planes[item.GetInstanceID()] = item;
                continue;
            }
            network++;
            Component ac = Read(item,"AircraftScript") as Component;
            if (!Active(ac)) continue;
            linked++;
            int key = ac.GetInstanceID();
            planes[key] = ac;
            flags[key] = Flag(item);
        }
        counts = network.ToString(inv)+"|"+linked.ToString(inv)+"|"+planes.Count.ToString(inv);
        // Never pick a subset from a larger set, or guess around unlinked network objects.
        if (planes.Count != 2 || network > 2 || network != linked || linked != flags.Count) return;
        List<int> ids = new List<int>(planes.Keys);
        ids.Sort();
        first = planes[ids[0]];
        second = planes[ids[1]];
        firstFlag = flags.ContainsKey(ids[0]) ? flags[ids[0]] : Flag(first);
        secondFlag = flags.ContainsKey(ids[1]) ? flags[ids[1]] : Flag(second);
        mode = linked == 2 ? "network" : "candidate";
    }

    string Track(Component ac, string flag)
    {
        object p = Read(ac,"GlobalPosition");
        string x = Num(p,"x"), y = Num(p,"y"), z = Num(p,"z");
        if (x == "" || y == "" || z == "") return null;
        object v = Read(ac,"Velocity");
        return string.Join("|",new string[] { ac.GetInstanceID().ToString(inv), flag,
            x,y,z,Num(v,"x"),Num(v,"y"),Num(v,"z") });
    }

    void Send(string msg)
    {
        byte[] data = Encoding.ASCII.GetBytes(msg);
        socket.Send(data,data.Length,peer);
    }

    void Status(float now, string code)
    {
        if (now < nextNotice) return;
        nextNotice = now + 0.5f;
        Send("WAIT9|"+code+"|"+(counts ?? "0|0|0"));
    }

    void LateUpdate()
    {
        if (socket == null) return;
        float now = Time.realtimeSinceStartup;
        try {
            // Only sample on a short, renewable request from the Windows listener.
            for (int n=0; n<4 && socket.Available>0; n++) {
                IPEndPoint from = new IPEndPoint(IPAddress.Any,0);
                byte[] request = socket.Receive(ref from);
                if (!IPAddress.Loopback.Equals(from.Address) ||
                    Encoding.ASCII.GetString(request) != "WM9-READ") continue;
                if (peer != null && now < until && !peer.Equals(from)) continue;
                if (peer == null || now >= until) nextScan = 0f;
                peer = from;
                until = now + 1.6f;
            }
            if (peer == null || now >= until) {
                peer = null;
                first = second = null;
                return;
            }
            if (now < nextSample) return;
            nextSample = now + 0.032f;
            if (now >= nextScan) {
                nextScan = now + 1f;
                Scan();
            }
            if (!Active(first) || !Active(second)) { Status(now,"PAIR"); return; }
            if (Time.timeScale == 0f) { Status(now,"PAUSE"); return; }
            string a = Track(first,firstFlag), b = Track(second,secondFlag);
            if (a == null || b == null) { Status(now,"POSITION"); return; }
            Send("WM9|"+(++seq).ToString(inv)+"|"+Time.time.ToString("R",inv)+"|"+
                now.ToString("R",inv)+"|"+mode+"|"+counts+"|"+a+"|"+b);
        } catch (SocketException) {
            peer = null;
        } catch (Exception ex) {
            if (now >= nextNotice) {
                Logger.LogWarning("Pair scan: "+ex.Message);
                try { Status(now,"ERROR"); } catch (Exception) { peer = null; }
            }
        }
    }

    void OnDestroy()
    {
        if (socket != null) socket.Close();
        socket = null;
    }
}

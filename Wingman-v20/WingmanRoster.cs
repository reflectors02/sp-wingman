// Wingman 1.7 - private lobby roster. Compatible with the Windows Framework C# compiler.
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

[BepInPlugin("flightlab.wingman.roster", "Wingman Roster", "1.7.0")]
public sealed class WingmanRoster : BaseUnityPlugin
{
    readonly CultureInfo inv = CultureInfo.InvariantCulture;
    UdpClient socket;
    IPEndPoint peer;
    float until, nextScan, nextSample, nextNotice;
    int seq;
    string counts;
    readonly string epoch = Guid.NewGuid().ToString("N");
    int serial;
    sealed class Plane {
        public Component aircraft, link;
        public int id;
        public string flag, label;
    }
    Dictionary<int,Plane> entries = new Dictionary<int,Plane>();
    bool valid;

    void Awake()
    {
        try {
            socket = new UdpClient(new IPEndPoint(IPAddress.Loopback,5571));
            socket.Client.Blocking = false;
            Logger.LogInfo("Wingman Roster ready on loopback UDP 5571");
        } catch (Exception ex) {
            Logger.LogWarning("Wingman Roster cannot start: "+ex.Message);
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

    // Use optional public display names only. A live flight number
    // remains available even when this build exposes neither property.
    static string Display(Component link, Component ac)
    {
        string label = Read(link,"PlayerName") as string;
        if (String.IsNullOrEmpty(label)) label = Read(ac,"AircraftName") as string;
        if (String.IsNullOrEmpty(label)) return "";
        if (label.Length > 48) label = label.Substring(0,48);
        return Convert.ToBase64String(Encoding.UTF8.GetBytes(label));
    }

    void Scan()
    {
        valid = false;
        Dictionary<int,Plane> next = new Dictionary<int,Plane>();
        int network = 0, linked = 0;
        foreach (Component item in Resources.FindObjectsOfTypeAll<Component>()) {
            if (item == null || item.GetType().Name != "NetworkAircraftScript" || !Active(item)) continue;
            network++;
            Component ac = Read(item,"AircraftScript") as Component;
            if (!Active(ac)) continue;
            linked++;
            int key = ac.GetInstanceID();
            if (next.ContainsKey(key)) continue;
            Plane p;
            if (!entries.TryGetValue(key,out p) || p.aircraft != ac || p.link != item)
                p = new Plane { aircraft=ac, link=item, id=++serial };
            p.flag = Flag(item);
            p.label = Display(item,ac);
            next.Add(key,p);
        }
        counts = network.ToString(inv)+"|"+linked.ToString(inv)+"|"+next.Count.ToString(inv);
        entries = next;
        valid = next.Count == linked && linked == network && next.Count <= 128;
    }

    string Track(Plane p)
    {
        if (!Active(p.aircraft) || !Active(p.link) ||
            (Read(p.link,"AircraftScript") as Component) != p.aircraft) return null;
        object pos = Read(p.aircraft,"GlobalPosition");
        object v = Read(p.aircraft,"Velocity");
        string[] fields = new string[] {p.id.ToString(inv),p.flag,
            Num(pos,"x"),Num(pos,"y"),Num(pos,"z"),
            Num(v,"x"),Num(v,"y"),Num(v,"z"),p.label};
        for (int i=2;i<8;i++) if (fields[i]=="") return null;
        return String.Join("|",fields);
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
        Send("WAITR|"+code+"|"+(counts ?? "0|0|0"));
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
                    Encoding.ASCII.GetString(request) != "WMR1-READ") continue;
                if (peer != null && now < until && !peer.Equals(from)) continue;
                if (peer == null || now >= until) nextScan = 0f;
                peer = from;
                until = now + 1.6f;
            }
            if (peer == null || now >= until) {
                peer = null;
                entries.Clear(); valid=false;
                return;
            }
            if (now < nextSample) return;
            nextSample = now + 0.032f;
            if (Time.timeScale == 0f) { Status(now,"PAUSE"); return; }
            if (now >= nextScan) {
                nextScan = now + 0.7f;
                Scan();
            }
            if (!valid) { Status(now,"LINKS"); return; }
            StringBuilder msg = new StringBuilder("WMR1|");
            msg.Append(epoch).Append("|").Append((++seq).ToString(inv)).Append("|")
               .Append(Time.time.ToString("R",inv)).Append("|").Append(now.ToString("R",inv))
               .Append("|").Append(entries.Count.ToString(inv));
            foreach (Plane p in entries.Values) {
                string row = Track(p);
                if (row == null) { nextScan = now; Status(now,"POSITION"); return; }
                msg.Append("|").Append(row);
            }
            Send(msg.ToString());
        } catch (SocketException) {
            peer = null;
        } catch (Exception ex) {
            if (now >= nextNotice) {
                Logger.LogWarning("Roster scan: "+ex.Message);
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

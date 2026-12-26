// Wingman 2.4 - read-only roster and flight telemetry on the same Unity frame.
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

[BepInPlugin("flightlab.wingman.roster", "Wingman Roster", "2.4.0")]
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
        public float lastSeen;
        public string flag, label;
    }
    Dictionary<int,Plane> entries = new Dictionary<int,Plane>();
    // Keep an ID through a transient linkage failure, never through a
    // change of Unity object. No positions or velocities are cached here.
    readonly Dictionary<int,Plane> known = new Dictionary<int,Plane>();
    bool extended, flightRows;
    int requestedId;
    int networkCount;

    void Awake()
    {
        try {
            socket = new UdpClient(new IPEndPoint(IPAddress.Loopback,5571));
            socket.Client.Blocking = false;
            Logger.LogInfo("Wingman Roster ready on loopback UDP 5571 (2.4)");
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
        try {
            double n = Convert.ToDouble(val,inv);
            return Double.IsNaN(n) || Double.IsInfinity(n) || Math.Abs(n)>1e12
                ? "" : n.ToString("R",inv);
        }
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

    void Scan(float now)
    {
        Dictionary<int,Plane> next = new Dictionary<int,Plane>();
        int network = 0, linked = 0;
        foreach (Component item in Resources.FindObjectsOfTypeAll<Component>()) {
            if (item == null || item.GetType().Name != "NetworkAircraftScript") continue;
            try {
                if (!Active(item)) continue;
                network++;
                Component ac = Read(item,"AircraftScript") as Component;
                if (!Active(ac)) continue;
                linked++;
                int key = ac.GetInstanceID();
                Plane p;
                if (known.TryGetValue(key,out p) && p.aircraft == ac &&
                    p.link != item && Active(p.link) &&
                    (Read(p.link,"AircraftScript") as Component) == ac) {
                    // Prefer the previously verified link if a second one
                    // briefly appears during spawn or network ownership changes.
                    continue;
                }
                if (next.ContainsKey(key)) continue;
                if (p == null || p.aircraft != ac || p.link != item || now-p.lastSeen>4f)
                    p = new Plane { aircraft=ac, link=item, id=++serial };
                p.flag = Flag(item);
                p.label = Display(item,ac);
                p.lastSeen = now;
                known[key] = p;
                next.Add(key,p);
            } catch (Exception) {
                // Unity can remove a different plane in the middle of a scan.
                // Only publish entries that finished all checks.
            }
        }
        List<int> expired = new List<int>();
        foreach (KeyValuePair<int,Plane> pair in known)
            if (pair.Value.aircraft == null || pair.Value.link == null ||
                now-pair.Value.lastSeen>4f) expired.Add(pair.Key);
        foreach (int key in expired) known.Remove(key);
        counts = network.ToString(inv)+"|"+linked.ToString(inv)+"|"+next.Count.ToString(inv);
        entries = next;
        networkCount = network;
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
        for (int i=2;i<5;i++) if (fields[i]=="") return null;
        if (fields[5]=="" || fields[6]=="" || fields[7]=="") {
            if (!extended) return null;
            // Proximity only. Never invent a zero velocity for a lost plane.
            fields[5]=fields[6]=fields[7]="";
        }
        if (!flightRows) return String.Join("|",fields);
        // Bound even the 128-plane case to one loopback datagram. Drop a
        // long display label instead of splitting a UTF-8 character.
        if (fields[8].Length>96) fields[8]="";
        string common = String.Join("|",fields);
        if (requestedId!=0 && p.id!=requestedId) return common+"||||||||";
        object ac = p.aircraft;
        object controls = Read(ac,"Controls");
        string[] detail = new string[] {
            Num(ac,"Altitude"), Num(ac,"PitchAngle"), Num(ac,"RollAngle"), Num(ac,"Heading"),
            Num(controls,"Throttle"), Num(controls,"Pitch"), Num(controls,"Roll"), Num(controls,"Yaw")
        };
        return common+"|"+String.Join("|",detail);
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
                if (!IPAddress.Loopback.Equals(from.Address)) continue;
                string command = Encoding.ASCII.GetString(request);
                int requested=0;
                bool flight=command=="WMR3-READ";
                if (command.StartsWith("WMR3-READ|",StringComparison.Ordinal)) {
                    string[] parts=command.Split('|');
                    if (parts.Length!=3 ||
                        !Int32.TryParse(parts[2],NumberStyles.None,inv,out requested) || requested<1) continue;
                    // After a game restart reply with the new session, but
                    // never apply an aircraft number from the old one.
                    if (parts[1]!=epoch) requested=0;
                    flight=true;
                }
                if (!flight && command != "WMR1-READ" && command != "WMR2-READ") continue;
                if (peer != null && now < until && !peer.Equals(from)) continue;
                if (peer == null || now >= until) {
                    nextScan = 0f;
                    extended = flightRows = false;
                    requestedId=0;
                }
                if (command == "WMR2-READ") extended = true;
                if (flight) {
                    extended=flightRows=true;
                    requestedId=requested;
                }
                peer = from;
                until = now + 1.6f;
            }
            if (peer == null || now >= until) {
                peer = null;
                entries.Clear(); known.Clear(); extended=flightRows=false; requestedId=0;
                return;
            }
            if (now < nextSample) return;
            nextSample = now + 0.032f;
            if (Time.timeScale == 0f) { Status(now,"PAUSE"); return; }
            if (now >= nextScan) {
                nextScan = now + 0.7f;
                Scan(now);
            }
            if (entries.Count > 128) { Status(now,"LIMIT"); return; }
            // Leave the old controller's strict packet contract in place.
            if (!extended && entries.Count != networkCount) { Status(now,"LINKS"); return; }
            StringBuilder rows = new StringBuilder();
            int published = 0;
            foreach (Plane p in entries.Values) {
                string row = null;
                try { row = Track(p); } catch (Exception) { }
                if (row == null) {
                    if (!extended) { Status(now,"POSITION"); return; }
                    continue;
                }
                rows.Append("|").Append(row);
                published++;
            }
            StringBuilder msg = new StringBuilder(flightRows ? "WMR3|" : extended ? "WMR2|" : "WMR1|");
            msg.Append(epoch).Append("|").Append((++seq).ToString(inv)).Append("|")
               .Append(Time.time.ToString("R",inv)).Append("|").Append(now.ToString("R",inv))
               .Append("|").Append(published.ToString(inv));
            if (extended) msg.Append("|").Append((networkCount-published).ToString(inv));
            msg.Append(rows.ToString());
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

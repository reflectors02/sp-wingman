// SP2 account roster. Read-only main-thread observations and loopback replies.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Net;
using System.Net.Sockets;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Security.Cryptography;
using System.Text;
using UnityEngine;
using BepInEx;
#if BEP6
using BepInEx.Unity.Mono;
#endif

[BepInPlugin("flightlab.wingman.accountroster", "Wingman Account Roster", "3.1.0")]
public sealed partial class WingmanAccountRoster : BaseUnityPlugin
{
    const string Network = "Assets.Scripts.Multiplayer.";
    static readonly CultureInfo Inv = CultureInfo.InvariantCulture;
    readonly string epoch = Guid.NewGuid().ToString("N");
    UdpClient socket;
    IPEndPoint peer;
    float until, nextScan, nextSample, nextNotice;
    int seq, serial;
    string counts = "0|0|0";
    Type playerType, aircraftType;
    readonly List<Component> players = new List<Component>();
    readonly List<Component> links = new List<Component>();

    // Cache lookups. Only the existing Roster 2.4 telemetry fields need
    // field/nonpublic fallback. Identity uses the public getters exclusively.
    static readonly Dictionary<Type,Dictionary<string,MemberInfo>> members =
        new Dictionary<Type,Dictionary<string,MemberInfo>>();
    static readonly HashSet<string> telemetry = new HashSet<string> {
        "GlobalPosition", "Velocity", "x", "y", "z", "Controls", "Altitude",
        "PitchAngle", "RollAngle", "Heading", "Throttle", "Pitch", "Roll", "Yaw"
    };

    static object Read(object source, string key)
    {
        if (source == null) return null;
        try {
            Type type = source.GetType();
            Dictionary<string,MemberInfo> map;
            if (!members.TryGetValue(type,out map)) {
                map = new Dictionary<string,MemberInfo>();
                members.Add(type,map);
            }
            MemberInfo member;
            if (!map.TryGetValue(key,out member)) {
                bool oldField = telemetry.Contains(key);
                BindingFlags flags = BindingFlags.Instance | BindingFlags.Public;
                if (oldField) flags |= BindingFlags.NonPublic;
                PropertyInfo prop = type.GetProperty(key,flags);
                member = prop;
                if (prop == null) {
                    if (oldField || signalFields.Contains(key)) member = type.GetField(key,flags);
                } else if (prop.GetGetMethod(oldField) == null || prop.GetIndexParameters().Length != 0)
                    member = null;
                map.Add(key,member);
            }
            if (member is PropertyInfo) return ((PropertyInfo)member).GetValue(source,null);
            if (member is FieldInfo) return ((FieldInfo)member).GetValue(source);
        } catch (Exception) {}
        return null;
    }

    static bool Active(Component item)
    {
        return item != null && item.gameObject != null && item.gameObject.activeInHierarchy;
    }

    static bool LiveReference(object item)
    {
        return item != null && !item.GetType().IsValueType &&
            (!(item is UnityEngine.Object) || (UnityEngine.Object)item != null);
    }

    static int PlayerNumber(Component c)
    {
        object id = Read(c,"PlayerId");
        return id is int && (int)id >= 0 ? (int)id : -1;
    }

    static string Num(object source, string key)
    {
        object val = Read(source,key);
        if (val == null) return "";
        try {
            double n = Convert.ToDouble(val,Inv);
            return Double.IsNaN(n) || Double.IsInfinity(n) || Math.Abs(n)>1e12
                ? "" : n.ToString("R",Inv);
        } catch (Exception) { return ""; }
    }

    static Type Resolve(string shortName)
    {
        foreach (Assembly a in AppDomain.CurrentDomain.GetAssemblies()) {
            try {
                Type t = a.GetType(Network+shortName,false);
                if (t != null && typeof(Component).IsAssignableFrom(t)) return t;
            } catch (Exception) {}
        }
        return null;
    }

    static void Find(Type type, List<Component> result)
    {
        result.Clear();
        foreach (UnityEngine.Object obj in Resources.FindObjectsOfTypeAll(type)) {
            Component c = obj as Component;
            if (Active(c)) result.Add(c);
        }
    }

    // Reference equality is deliberate. Unity's instance numbers can be
    // reused, and different players may have exactly the same display name.
    sealed class ReferenceComparer : IEqualityComparer<object>
    {
        public new bool Equals(object a, object b) { return object.ReferenceEquals(a,b); }
        public int GetHashCode(object o) { return RuntimeHelpers.GetHashCode(o); }
    }
    static readonly ReferenceComparer References = new ReferenceComparer();

    sealed class Ticket
    {
        public int id;
        public Component link;
        public string account, role;
    }
    readonly ConditionalWeakTable<Component,Ticket> tickets = new ConditionalWeakTable<Component,Ticket>();

    int AircraftNumber(Plane plane, string account)
    {
        Ticket t;
        // Replacing the aircraft or its network component always starts a
        // new number. A new verified account on a reused object does too.
        if (!tickets.TryGetValue(plane.craft,out t) || !object.ReferenceEquals(t.link,plane.link) ||
            (account != "" && t.account != null && t.account != account) ||
            (plane.role != "unknown" && t.role != null && t.role != plane.role)) {
            tickets.Remove(plane.craft);
            t = new Ticket { id=++serial, link=plane.link };
            tickets.Add(plane.craft,t);
        }
        if (account != "") t.account=account;
        if (plane.role != "unknown") t.role=plane.role;
        return t.id;
    }

    readonly Dictionary<ulong,string> keys = new Dictionary<ulong,string>();
    string AccountKey(ulong id)
    {
        if (id < 1000000000000000UL) return "";
        string key;
        if (keys.TryGetValue(id,out key)) return key;
        byte[] input = Encoding.ASCII.GetBytes("Wingman.SP2.v1|"+id.ToString(Inv));
        using (SHA256 sha = SHA256.Create()) {
            byte[] hash = sha.ComputeHash(input);
            StringBuilder text = new StringBuilder(32);
            for (int i=0; i<16; ++i) text.Append(hash[i].ToString("x2",Inv));
            key=text.ToString();
        }
        if (keys.Count>=512) keys.Clear();
        keys.Add(id,key);
        return key;
    }

    static string Display(Component player)
    {
        string label = Read(player,"Name") as string;
        if (String.IsNullOrEmpty(label)) return "";
        if (label.Length>48) label=label.Substring(0,48);
        if (Char.IsHighSurrogate(label[label.Length-1])) label=label.Substring(0,label.Length-1);
        return Convert.ToBase64String(Encoding.UTF8.GetBytes(label));
    }

    sealed class Person
    {
        public Component player;
        public object scene;
        public ulong steam;
    }

    sealed class Plane
    {
        public Component link, craft;
        public object scene;
        public int number, ticketId;
        public string role;
    }

    // Duplicates remain ambiguous for the entire frame, including the case
    // where the other object is still loading and has no usable position.
    readonly Dictionary<int,Person> people = new Dictionary<int,Person>();
    readonly Dictionary<object,int> sceneOwners = new Dictionary<object,int>(References);
    readonly Dictionary<ulong,int> accountOwners = new Dictionary<ulong,int>();
    readonly Dictionary<int,int> linkNumbers = new Dictionary<int,int>();
    readonly Dictionary<object,int> linkScenes = new Dictionary<object,int>(References);
    readonly Dictionary<object,int> craftLinks = new Dictionary<object,int>(References);
    readonly List<Plane> planes = new List<Plane>();

    static void Count<T>(Dictionary<T,int> map,T item)
    {
        int n;
        map.TryGetValue(item,out n);
        map[item]=n+1;
    }

    void ClearFrame()
    {
        people.Clear(); sceneOwners.Clear(); accountOwners.Clear();
        linkNumbers.Clear(); linkScenes.Clear(); craftLinks.Clear(); planes.Clear();
    }

    void SampleObjects()
    {
        // Only discovery is periodic. Rebuild the associations from current
        // getters on every emission, even when a network object survives a swap.
        ClearFrame();
        foreach (Component player in players) {
            if (!Active(player)) continue;
            int number = PlayerNumber(player);
            object scene = Read(player,"FlightScenePlayer");
            object steam = Read(player,"SteamId");
            ulong id = steam is ulong ? (ulong)steam : 0UL;
            if (id != 0UL) Count(accountOwners,id);
            if (LiveReference(scene)) Count(sceneOwners,scene);
            if (number<0) continue;
            if (people.ContainsKey(number)) people[number]=null;
            else people.Add(number,new Person { player=player, scene=scene, steam=id });
        }
        int local=0;
        foreach (Component link in links) {
            if (!Active(link)) continue;
            int number = PlayerNumber(link);
            object scene = Read(link,"Player");
            if (number>=0) Count(linkNumbers,number);
            if (LiveReference(scene)) Count(linkScenes,scene);
            Component craft = Read(link,"AircraftScript") as Component;
            if (!Active(craft)) continue;
            Count(craftLinks,(object)craft);
            object primary = Read(craft,"IsPrimaryLocalPlayer");
            object remote = Read(craft,"RemoteAircraft");
            string role="unknown";
            if (true.Equals(primary) && false.Equals(remote)) { role="local"; ++local; }
            else if (false.Equals(primary) && true.Equals(remote)) role="remote";
            planes.Add(new Plane { link=link, craft=craft, number=number, scene=scene, role=role });
        }
        if (local>1) foreach (Plane p in planes) if (p.role=="local") p.role="unknown";
    }

    Person Match(Plane plane)
    {
        Person p;
        if (plane.number<0 || !LiveReference(plane.scene) ||
            !people.TryGetValue(plane.number,out p) || p==null || !Active(p.player) ||
            !object.ReferenceEquals(plane.scene,p.scene) || sceneOwners[p.scene]!=1 ||
            linkNumbers[plane.number]!=1 || linkScenes[plane.scene]!=1) return null;
        object cockpit = Read(plane.craft,"Player");
        if (cockpit != null && !object.ReferenceEquals(cockpit,p.scene)) return null;
        return p;
    }

    string Track(Plane plane)
    {
        Component ac=plane.craft;
        if (craftLinks[ac]!=1 || !Active(ac) || !Active(plane.link) ||
            !object.ReferenceEquals(Read(plane.link,"AircraftScript"),ac)) return null;
        object pos = Read(ac,"GlobalPosition");
        object v = Read(ac,"Velocity");
        string[] fields = new string[18];
        for (int i=0; i<fields.Length; ++i) fields[i]="";
        fields[1]=plane.role;
        fields[2]=Num(pos,"x"); fields[3]=Num(pos,"y"); fields[4]=Num(pos,"z");
        if (fields[2]=="" || fields[3]=="" || fields[4]=="") return null;
        fields[5]=Num(v,"x"); fields[6]=Num(v,"y"); fields[7]=Num(v,"z");
        if (fields[5]=="" || fields[6]=="" || fields[7]=="") fields[5]=fields[6]=fields[7]="";
        Person match = Match(plane);
        if (match!=null) {
            fields[8]=Display(match.player);
            if (match.steam!=0UL && accountOwners[match.steam]==1)
                fields[17]=AccountKey(match.steam);
        }
        plane.ticketId=AircraftNumber(plane,fields[17]);
        fields[0]=plane.ticketId.ToString(Inv);
        if (plane.role=="local") {
            object controls=Read(ac,"Controls");
            fields[9]=Num(ac,"Altitude"); fields[10]=Num(ac,"PitchAngle");
            fields[11]=Num(ac,"RollAngle"); fields[12]=Num(ac,"Heading");
            fields[13]=Num(controls,"Throttle"); fields[14]=Num(controls,"Pitch");
            fields[15]=Num(controls,"Roll"); fields[16]=Num(controls,"Yaw");
        }
        return String.Join("|",fields);
    }

    void Send(string msg)
    {
        byte[] data=Encoding.ASCII.GetBytes(msg);
        socket.Send(data,data.Length,peer);
    }

    void Status(float now, string code)
    {
        if (now<nextNotice) return;
        nextNotice=now+.5f;
        Send("WAITR|"+code+"|"+counts);
    }

    void Publish(float now)
    {
        signalFrame=-1f; // A failed or oversized frame cannot authorize observations.
        SampleObjects();
        StringBuilder rows = new StringBuilder();
        int published=0;
        foreach (Plane p in planes) {
            string row=Track(p);
            if (row==null) continue;
            rows.Append("|").Append(row);
            ++published;
        }
        counts=links.Count.ToString(Inv)+"|"+planes.Count.ToString(Inv)+"|"+published.ToString(Inv);
        if (rows.Length>64000) { Status(now,"LIMIT"); return; }
        StringBuilder msg = new StringBuilder("WMA1|");
        msg.Append(epoch).Append("|").Append((++seq).ToString(Inv)).Append("|")
           .Append(Time.time.ToString("R",Inv)).Append("|").Append(now.ToString("R",Inv))
           .Append("|").Append(published.ToString(Inv)).Append("|")
           .Append((links.Count-published).ToString(Inv)).Append(rows.ToString());
        Send(msg.ToString());
        signalFrame=now;
    }

    void Awake()
    {
        try {
            socket=new UdpClient(new IPEndPoint(IPAddress.Loopback,5578));
            socket.Client.Blocking=false;
            Logger.LogInfo("Wingman Account Roster ready on loopback UDP 5578 (3.1.0)");
        } catch (Exception ex) {
            Logger.LogWarning("Account roster failed to open UDP 5578. "+ex.GetType().Name);
            OnDestroy();
            return;
        }
        OpenSignals();
    }

    void LateUpdate()
    {
        if (socket==null) return;
        float now=Time.realtimeSinceStartup;
        try {
            for (int i=0; i<4 && socket.Available>0; ++i) {
                IPEndPoint from=new IPEndPoint(IPAddress.Any,0);
                byte[] bytes=socket.Receive(ref from);
                if (!IPAddress.Loopback.Equals(from.Address) || Encoding.ASCII.GetString(bytes)!="WMA1-READ")
                    continue;
                if (peer!=null && now<until && !peer.Equals(from)) continue;
                if (peer==null || now>=until) { nextScan=0f; nextNotice=0f; }
                peer=from;
                until=now+1.6f;
            }
            if (peer==null || now>=until) {
                peer=null;
                if (players.Count!=0 || links.Count!=0 || keys.Count!=0) {
                    players.Clear(); links.Clear(); keys.Clear(); ClearFrame();
                }
                return;
            }
            if (now<nextSample) return;
            nextSample=now+.032f;
            if (Time.timeScale==0f) { Status(now,"PAUSE"); return; }
            if (now>=nextScan) {
                if (playerType==null) playerType=Resolve("NetworkPlayerScript");
                if (aircraftType==null) aircraftType=Resolve("NetworkAircraftScript");
                if (playerType==null || aircraftType==null) { Status(now,"TYPES"); return; }
                Find(playerType,players);
                Find(aircraftType,links);
                nextScan=now+.35f;
            }
            if (players.Count>128 || links.Count>128) { Status(now,"LIMIT"); return; }
            Publish(now);
        } catch (SocketException) {
            peer=null;
        } catch (Exception ex) {
            nextScan=0f;
            if (now>=nextNotice) {
                Logger.LogWarning("Account roster sample failed. "+ex.GetType().Name);
                try { Status(now,"ERROR"); } catch (Exception) { peer=null; }
            }
        } finally { PollSignals(now); }
    }

    void OnDestroy()
    {
        CloseSignals();
        if (socket!=null) socket.Close();
        socket=null;
        players.Clear(); links.Clear(); keys.Clear(); ClearFrame();
    }
}

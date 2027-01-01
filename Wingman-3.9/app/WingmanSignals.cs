// Optional read-only companion to WMA1. No game assembly reference, input
// injection, game method patches or changes to the original roster protocol.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.Net;
using System.Net.Sockets;
using System.Reflection;
using System.Text;
using UnityEngine;

public sealed partial class WingmanAccountRoster
{
    // Some SP2 builds expose event arguments or telemetry as public fields.
    // This list never enables nonpublic access or changes any identity check.
    static readonly HashSet<string> signalFields = new HashSet<string> {
        "FiredBy", "Aircraft", "TargetingSystem", "GunsWeaponSystem", "SelectedWeaponSystem",
        "Ammo", "FireGuns", "FireWeapons", "CurrentTrackedTarget", "CurrentWarningState",
        "IsLocked", "Fired", "Detonated", "OutOfFuel", "CurrentTarget", "Target", "IsDead",
        "LandingGearDown", "WheelParts", "IsGrounded", "AltitudeAgl", "Fuel", "InitialFuelCapacity",
        "GForce", "Acceleration"
    };

    UdpClient signals;
    IPEndPoint signalPeer;
    float signalUntil, signalFrame=-1f, lastSample=-1f;
    long signalSeq;
    int signalLocal, signalLeader;
    Watch localWatch, leaderWatch;
    readonly ThreatScan threats = new ThreatScan();

    void OpenSignals()
    {
        try {
            signals=new UdpClient(new IPEndPoint(IPAddress.Loopback,5579));
            signals.Client.Blocking=false;
            Logger.LogInfo("Wingman radio observer ready on loopback UDP 5579 (WME1)");
        } catch (Exception ex) {
            CloseSignals();
            Logger.LogWarning("Optional Wingman radio observer unavailable. "+ex.GetType().Name);
        }
    }

    void CloseSignals()
    {
        StopSignals();
        try { if (signals!=null) signals.Close(); } catch (Exception) {}
        signals=null;
    }

    void OnDisable() { StopSignals(); }

    void StopSignals()
    {
        signalPeer=null;
        if (localWatch!=null) localWatch.Dispose();
        if (leaderWatch!=null) leaderWatch.Dispose();
        localWatch=leaderWatch=null;
        threats.Clear();
    }

    void PollSignals(float now)
    {
        if (signals==null) return;
        try {
            bool ready=peer!=null && now<until && Time.timeScale>0f &&
                signalFrame>=0f && now-signalFrame<.20f;
            if (signalPeer!=null && (!ready || now>=signalUntil)) StopSignals();
            for (int i=0; i<4 && signals.Available>0; ++i) {
                IPEndPoint from=new IPEndPoint(IPAddress.Any,0);
                byte[] request=signals.Receive(ref from);
                if (!ready || !IPAddress.Loopback.Equals(from.Address) || request.Length>80 ||
                    (signalPeer!=null && !signalPeer.Equals(from))) continue;
                string[] fields=Encoding.ASCII.GetString(request).Split('|');
                int local,leader;
                if (fields.Length!=4 || fields[0]!="WME1-READ" || fields[1]!=epoch ||
                    !Int32.TryParse(fields[2],NumberStyles.None,Inv,out local) || local<=0 ||
                    !Int32.TryParse(fields[3],NumberStyles.None,Inv,out leader) || leader<0 ||
                    leader==local) continue;
                signalPeer=from;
                signalLocal=local;
                signalLeader=leader;
                signalUntil=now+1.5f;
                lastSample=-1f;
            }
            if (signalPeer==null || signalFrame==lastSample) return;
            lastSample=signalFrame;
            // Only attach to the actual objects that produced accepted WMA1 rows.
            Component localCraft=null, remoteCraft=null;
            foreach (Plane p in planes) {
                if (p.ticketId==signalLocal && p.role=="local") localCraft=p.craft;
                if (signalLeader>0 && p.ticketId==signalLeader && p.role=="remote") remoteCraft=p.craft;
            }
            if (!Active(localCraft)) { StopSignals(); return; }
            Bind(ref localWatch,localCraft,signalLocal);
            Bind(ref leaderWatch,remoteCraft,signalLeader);
            threats.Scan(localCraft,now);
            localWatch.Poll(now);
            if (leaderWatch!=null) leaderWatch.Poll(now);
        } catch (Exception) {
            // A mod conflict, stale socket or missing game data must never
            // break the main account roster. Re-prime on the next lease.
            StopSignals();
        }
    }

    void Bind(ref Watch watch, Component craft, int id)
    {
        if (watch!=null && (watch.id!=id || !ReferenceEquals(watch.craft,craft))) {
            watch.Dispose();
            watch=null;
        }
        if (watch==null && Active(craft)) watch=new Watch(this,craft,id);
    }

    void Emit(Watch watch, string kind, string detail)
    {
        try {
            float now=Time.realtimeSinceStartup;
            if (signals==null || signalPeer==null || now>=signalUntil || Time.timeScale==0f ||
                now>=until || now-signalFrame>=.20f || (localWatch!=watch && leaderWatch!=watch)) return;
            byte[] data=Encoding.ASCII.GetBytes("WME1|"+epoch+"|"+(++signalSeq).ToString(Inv)+
                "|"+watch.id.ToString(Inv)+"|"+kind+"|"+detail);
            signals.Send(data,data.Length,signalPeer);
        } catch (Exception) {} // Never throw back into an SP2 event publisher.
    }

    // Bind to the public event's exact delegate signature without depending
    // on Game.dll at compile time. No fallback writes to delegate fields.
    sealed class Hook
    {
        object source;
        EventInfo evt;
        Delegate handler;
        Action<object> callback;

        public void Call0() { Dispatch(null); }
        public void Call1<A>(A a) { Dispatch(a); }
        public void Call2<A,B>(A a,B b) { Dispatch(b); }
        public void Call3<A,B,C>(A a,B b,C c) { Dispatch(c); }

        void Dispatch(object arg)
        {
            try { if (callback!=null) callback(arg); } catch (Exception) {}
        }

        public static Hook Subscribe(object source,string name,Action<object> callback)
        {
            try {
                EventInfo evt=source.GetType().GetEvent(name,BindingFlags.Instance|BindingFlags.Public);
                if (evt==null || evt.GetAddMethod()==null || evt.GetRemoveMethod()==null) return null;
                MethodInfo invoke=evt.EventHandlerType.GetMethod("Invoke");
                ParameterInfo[] args=invoke.GetParameters();
                if (invoke.ReturnType!=typeof(void) || args.Length>3) return null;
                Type[] types=new Type[args.Length];
                for (int i=0; i<args.Length; ++i) types[i]=args[i].ParameterType;
                MethodInfo method=typeof(Hook).GetMethod("Call"+args.Length.ToString(Inv));
                if (args.Length>0) method=method.MakeGenericMethod(types);
                Hook hook=new Hook { source=source, evt=evt, callback=callback };
                hook.handler=Delegate.CreateDelegate(evt.EventHandlerType,hook,method);
                evt.AddEventHandler(source,hook.handler);
                return hook;
            } catch (Exception) { return null; }
        }

        public void Remove()
        {
            callback=null;
            try { evt.RemoveEventHandler(source,handler); } catch (Exception) {}
        }
    }

    // A warning state by itself is never evidence of an inbound missile.
    // Match live missiles' TrackedTarget by object identity, once per scan
    // for both observed aircraft. The first scan only seeds edge detection.
    sealed class ThreatScan
    {
        Type missile,sam;
        bool resolved;
        float next;
        readonly HashSet<object> targets=new HashSet<object>(References);

        public void Clear() { targets.Clear(); next=0f; }

        public void Scan(Component craft,float now)
        {
            if (now<next) return;
            next=now+.25f;
            targets.Clear();
            if (!resolved) {
                resolved=true;
                Assembly game=craft.GetType().Assembly;
                missile=game.GetType("Assets.Scripts.Craft.Parts.Modifiers.Weapons.MissileScript",false);
                sam=game.GetType("Assets.Scripts.Flight.WorldObjects.Combat.AntiAircraftMissileScript",false);
            }
            ScanType(missile,true);
            ScanType(sam,false);
        }

        void ScanType(Type type,bool airborne)
        {
            if (type==null || !typeof(Component).IsAssignableFrom(type)) return;
            try {
                int budget=512;
                foreach (UnityEngine.Object obj in Resources.FindObjectsOfTypeAll(type)) {
                    if (--budget<0) break;
                    if (!Active(obj as Component) || !true.Equals(Read(obj,"isActiveAndEnabled"))) continue;
                    if (airborne && (!true.Equals(Read(obj,"Fired")) || !false.Equals(Read(obj,"Detonated")) ||
                        !false.Equals(Read(obj,"OutOfFuel")) || !true.Equals(Read(obj,"IsLocked")))) continue;
                    object tracked=Read(obj,airborne ? "CurrentTarget" : "Target");
                    object target=Read(tracked,"Target");
                    if (!false.Equals(Read(target,"IsDead"))) continue;
                    targets.Add(target);
                    object aircraft=Read(Read(target,"Player"),"Aircraft");
                    if (LiveReference(aircraft)) targets.Add(aircraft);
                }
            } catch (Exception) {}
        }

        public bool? Incoming(Component craft)
        {
            if (missile==null && sam==null) return null;
            object target=Read(craft,"Target");
            return targets.Contains(craft) || (LiveReference(target) && targets.Contains(target));
        }
    }

    sealed class Watch
    {
        readonly WingmanAccountRoster owner;
        public readonly Component craft;
        public readonly int id;
        object targeting,lastGun,lastWeapon;
        int? gunAmmo,weaponAmmo;
        bool burst,dead,hasTracker;
        float heartbeat,nextDamage,nextFlight;
        readonly Dictionary<string,Hook> hooks=new Dictionary<string,Hook>();
        readonly Dictionary<string,bool> states=new Dictionary<string,bool>();
        readonly HashSet<string> channels=new HashSet<string>();

        public Watch(WingmanAccountRoster owner,Component craft,int id)
        {
            this.owner=owner; this.craft=craft; this.id=id;
            Listen(craft,"OnAircraftDamaged","damage");
            Listen(craft,"AircraftKilled","destroyed");
        }

        public void Dispose()
        {
            foreach (Hook hook in hooks.Values) hook.Remove();
            hooks.Clear();
        }

        void Listen(object source,string evt,string kind)
        {
            Hook old;
            if (hooks.TryGetValue(kind,out old)) { old.Remove(); hooks.Remove(kind); }
            if (!LiveReference(source)) return;
            Hook hook=Hook.Subscribe(source,evt,delegate(object args) {
                if (dead) return;
                if (kind=="damage") {
                    float now=Time.realtimeSinceStartup;
                    if (now<nextDamage) return;
                    nextDamage=now+.20f;
                } else if (kind=="destroyed") {
                    if (!ReferenceEquals(Read(args,"Aircraft"),craft)) return;
                    dead=true;
                } else if (!ReferenceEquals(Read(args,"FiredBy"),craft)) return;
                owner.Emit(this,kind,"");
            });
            if (hook!=null) hooks.Add(kind,hook);
        }

        void SetTargeting(object current)
        {
            targeting=current;
            hasTracker=current!=null && current.GetType().GetMember("CurrentTrackedTarget",
                MemberTypes.Property|MemberTypes.Field,BindingFlags.Instance|BindingFlags.Public).Length!=0;
            Listen(current,"MissileFired","missile");
            Listen(current,"RocketFired","rocket");
            Listen(current,"BombFired","bomb");
            states.Remove("lock");
            states.Remove("locked");
            gunAmmo=weaponAmmo=null;
            lastGun=lastWeapon=null;
            burst=false;
        }

        // Unknown data breaks continuity. The first known sample primes
        // the edge without speaking, including after respawn or pause.
        bool Rise(string key,bool? value)
        {
            if (!value.HasValue) { states.Remove(key); return false; }
            bool previous;
            bool known=states.TryGetValue(key,out previous);
            states[key]=value.Value;
            return known && !previous && value.Value;
        }

        void Edge(string kind,bool? value)
        {
            if (value.HasValue) channels.Add(kind);
            if (Rise(kind,value)) owner.Emit(this,kind,"");
        }

        static int? Ammo(object system)
        {
            object value=Read(system,"Ammo");
            if (!(value is int) || (int)value<0 || (int)value==Int32.MaxValue) return null;
            return (int)value;
        }

        void Weapons(object controls)
        {
            bool? fire=Read(controls,"FireGuns") as bool?;
            bool? release=Read(controls,"FireWeapons") as bool?;
            if (fire.HasValue || release.HasValue) channels.Add("trigger");
            if (Rise("FireGuns",fire)) owner.Emit(this,"trigger","FireGuns");
            if (Rise("FireWeapons",release)) owner.Emit(this,"trigger","FireWeapons");
            object guns=Read(targeting,"GunsWeaponSystem");
            object selected=Read(targeting,"SelectedWeaponSystem");
            if (ReferenceEquals(selected,guns)) selected=null;
            int? count=Ammo(guns), stores=Ammo(selected);
            if (count.HasValue || stores.HasValue) channels.Add("empty");
            if (count.HasValue && fire.HasValue) channels.Add("guns");
            if (fire!=true || !ReferenceEquals(lastGun,guns)) burst=false;
            if (ReferenceEquals(lastGun,guns) && gunAmmo>count) {
                if (fire==true && !burst) { owner.Emit(this,"guns",""); burst=true; }
                if (count==0) owner.Emit(this,"empty","guns");
            }
            if (ReferenceEquals(lastWeapon,selected) && weaponAmmo>0 && stores==0)
                owner.Emit(this,"empty","selected");
            lastGun=guns; gunAmmo=count;
            lastWeapon=selected; weaponAmmo=stores;
            object warning=Read(targeting,"CurrentWarningState");
            Edge("locked",warning==null ? (bool?)null : warning.ToString()=="Locked");
            object tracked=Read(targeting,"CurrentTrackedTarget");
            Edge("lock",tracked==null && hasTracker ? false : Read(tracked,"IsLocked") as bool?);
        }

        static double Number(object source,string key)
        {
            object value=Read(source,key);
            if (value is float || value is double || value is int) {
                double n=Convert.ToDouble(value,Inv);
                if (!Double.IsInfinity(n)) return n;
            }
            return Double.NaN;
        }

        bool? grounded;
        float touchSince;

        void Wheels(float now)
        {
            IEnumerable wheels=Read(craft,"WheelParts") as IEnumerable;
            bool? contact=null;
            if (wheels!=null) {
                int budget=64;
                foreach (object wheel in wheels) {
                    if (--budget<0) { contact=null; break; }
                    bool? down=Read(wheel,"IsGrounded") as bool?;
                    if (down==true) { contact=true; break; }
                    if (down.HasValue) contact=false;
                }
            }
            if (contact.HasValue) { channels.Add("takeoff"); channels.Add("landed"); }
            if (!contact.HasValue || !grounded.HasValue || grounded==contact) {
                grounded=contact;
                touchSince=now;
            } else if (now-touchSince>=.50f) {
                grounded=contact;
                owner.Emit(this,contact.Value ? "landed" : "takeoff","");
            }
        }

        void Flight(float now,object controls)
        {
            Wheels(now);
            bool? gear=Read(controls,"LandingGearDown") as bool?;
            Edge("gear_up",!gear);
            double capacity=Number(craft,"InitialFuelCapacity"), fuel=Number(craft,"Fuel");
            Edge("fuel_low",capacity>0 && fuel>=0 ? fuel/capacity<=.15 : (bool?)null);
            double agl=Number(craft,"AltitudeAgl"), vy=Number(Read(craft,"Velocity"),"y");
            Edge("terrain",agl>=0 && !Double.IsNaN(vy) ? agl<120 && vy < -8 && grounded!=true && gear!=true : (bool?)null);
            double g=Number(craft,"GForce");
            if (Double.IsNaN(g)) {
                object a=Read(craft,"Acceleration");
                double x=Number(a,"x"), y=Number(a,"y")+9.81, z=Number(a,"z");
                g=Math.Sqrt(x*x+y*y+z*z)/9.81;
            }
            Edge("high_g",Double.IsNaN(g) ? (bool?)null : Math.Abs(g)>=6 && grounded!=true);
        }

        public void Poll(float now)
        {
            if (dead) return;
            object current=Read(craft,"TargetingSystem");
            if (!ReferenceEquals(current,targeting)) SetTargeting(current);
            object controls=Read(craft,"Controls");
            Weapons(controls);
            Edge("incoming",owner.threats.Incoming(craft));
            if (now>=nextFlight) {
                nextFlight=now+.10f;
                try { Flight(now,controls); } catch (Exception) {}
            }
            if (now>=heartbeat) {
                heartbeat=now+1f;
                // Status denotes observable channels, never a guarantee that
                // another machine actually replicates their values.
                List<string> names=new List<string>(channels);
                names.AddRange(hooks.Keys);
                names.Sort(StringComparer.Ordinal);
                owner.Emit(this,"status",names.Count==0 ? "none" : String.Join(",",names.ToArray()));
                channels.Clear();
            }
        }
    }
}

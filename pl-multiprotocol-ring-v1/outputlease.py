"""Short process-owned physical-output lease; no automatic rearm."""
import contextlib,threading,time

def state(dev):
    v=int((dev/"guard_status").read_text(),0)
    return {"allow":bool(v&1),"external_permit":bool(v&2),"stable":bool(v&4),"zero_seen":bool(v&8)}

@contextlib.contextmanager
def lease(dev,l):
    # No stale tasks may be present at the transition from safe to armed.
    if not (dev/"guard_arm").is_file() or not (dev/"guard_heartbeat").is_file():
        raise RuntimeError("guard lease driver not installed")
    if state(dev)["allow"]:
        raise RuntimeError("guard already armed; stop first")
    l.clear()
    if l.req(14,6) or any(l.read_mask(k) for k in (1,2,3,4,5)):
        raise RuntimeError("PL not idle")
    if not (state(dev)["external_permit"] and state(dev)["stable"]):
        raise RuntimeError("external hardware permit CH66 is not stable/high")
    stop=threading.Event()
    failure=[]
    def feed():
        try:
            while not stop.wait(.020):
                (dev/"guard_heartbeat").write_text("1\n")
                if not state(dev)["allow"]:
                    raise RuntimeError("physical guard tripped")
        except Exception as e:
            failure.append(e)
            try:(dev/"guard_disarm").write_text("1\n")
            except Exception:pass
    def check():
        if failure or not state(dev)["allow"]:
            raise RuntimeError("physical output lease lost; explicit new operation required")
    worker=None
    try:
        (dev/"guard_arm").write_text("1\n")
        check()
        worker=threading.Thread(target=feed,daemon=True);worker.start()
        yield check
        check()
    finally:
        stop.set()
        if worker:worker.join(.15)
        try:
            (dev/"guard_disarm").write_text("1\n")
            if state(dev)["allow"]:raise RuntimeError("guard disarm readback failed")
        finally:l.clear()

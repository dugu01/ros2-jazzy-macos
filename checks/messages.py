import os, subprocess as sp, signal, time, uuid
from pathlib import Path

def exchange(middleware, sender, receiver):
    topic = '/probe_' + uuid.uuid4().hex
    env = dict(os.environ, RMW_IMPLEMENTATION=middleware, ROS_AUTOMATIC_DISCOVERY_RANGE='LOCALHOST')
    children = []
    try:
        for pkg, role in [(sender,'talker'), (receiver,'listener')]:
            exe = Path('install/lib') / ('demo_nodes_' + pkg) / role
            proc = sp.Popen([str(exe), '--ros-args', '-r', 'chatter:='+topic],
                            env=env, stdout=sp.PIPE, stderr=sp.STDOUT)
            children.append(proc)
        deadline = time.monotonic()+25
        while time.monotonic()<deadline:
            if any(p.poll() is not None for p in children):
                raise RuntimeError('Node stopped early')
            try:
                proc.communicate(timeout=0.5)
            except sp.TimeoutExpired as e:
                if b'I heard: [Hello World:' in (e.output or b''):
                    print('PASS',middleware,sender,receiver)
                    return
        raise RuntimeError('No matching message')
    finally:
        for child in children:
            if child.poll() is None:
                child.send_signal(signal.SIGINT)
            try:
                out,_=child.communicate(timeout=4)
            except sp.TimeoutExpired:
                child.kill()
                out,_=child.communicate()
            print(out[-700:].decode(errors='replace'))

if __name__=='__main__':
    errors=[]
    for rmw in ('rmw_fastrtps_cpp','rmw_cyclonedds_cpp'):
        for tx,rx in [('cpp','py'),('py','cpp')]:
            try:
                exchange(rmw,tx,rx)
            except Exception as e:
                errors.append((rmw,tx,rx,str(e)))
    if errors:
        raise SystemExit(str(errors))

from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
with TemporaryDirectory() as tmp:
    f=Path(tmp)/'probe.cmake'
    for target in ('arm64','x86_64'):
        for pkg in ('tlsf/tlsf','realtime_support/tlsf_cpp','rviz/rviz_ogre_vendor'):
            cm=(Path('src/ros2')/pkg/'CMakeLists.txt').read_text()
            if pkg.startswith('rviz'):
                snippet=cm[cm.index('set(OGRE_CMAKE_ARGS)'):cm.index('ament_vendor(ogre_vendor')]
                snippet+='\nmessage("args=${OGRE_CMAKE_ARGS}")'
            else:
                snippet=cm[cm.index('if(WIN32'):cm.index('# Default to C++17' if 'cpp' in pkg else '# Default to C11')]
                snippet+='\nmessage("active")'
            f.write_text('set(APPLE TRUE)\nset(CMAKE_OSX_ARCHITECTURES '+target+')\n'+snippet)
            s=subprocess.check_output(['cmake','-P',str(f)],stderr=subprocess.STDOUT,text=True)
            expected='ARCHITECTURES:STRING=arm64' if pkg.startswith('rviz') else 'active'
            assert (expected in s)==(target=='arm64'),s
            print(pkg,target,s.strip())

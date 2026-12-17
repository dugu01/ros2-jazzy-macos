"""Exercise generated C capsules in the current Python interpreter."""
import ctypes as c
from importlib import import_module
from pathlib import Path
import platform
import subprocess

from builtin_interfaces.msg import Time


def bind(capsule, result, *args):
    extract = c.pythonapi.PyCapsule_GetPointer
    extract.restype = c.c_void_p
    extract.argtypes = [c.py_object, c.c_char_p]
    # ROS conversion calls the CPython C API and must keep the GIL.
    return c.PYFUNCTYPE(result, *args)(extract(capsule, None))


def check(suffix):
    binding = import_module('builtin_interfaces.builtin_interfaces_s__' + suffix)
    make = bind(binding.create_ros_message_msg__msg__time, c.c_void_p)
    destroy = bind(binding.destroy_ros_message_msg__msg__time, None, c.c_void_p)
    encode = bind(binding.convert_from_py_msg__msg__time, c.c_bool, c.py_object, c.c_void_p)
    decode = bind(binding.convert_to_py_msg__msg__time, c.py_object, c.c_void_p)
    for index in range(1000):
        value = Time(sec=-index, nanosec=999999999 - index)
        message = make()
        if not message:
            raise MemoryError('create_ros_message')
        try:
            if not encode(value, message) or decode(message) != value:
                raise RuntimeError(f'conversion mismatch at {index}')
        finally:
            destroy(message)
    print(f'{suffix} passed 1000 round trips')


if __name__ == '__main__':
    if platform.machine() != 'arm64':
        raise SystemExit('Require native arm64')
    libs = list(Path('install/lib').glob('lib*__rosidl_generator_py.dylib'))
    if not libs:
        raise SystemExit('No generated libraries')
    for lib in libs:
        if 'libpython' in subprocess.check_output(['otool', '-L', lib], text=True):
            raise SystemExit(f'Unexpected direct libpython linkage in {lib}')
    print(f'Checked {len(libs)} generated dylibs')
    for name in ['rosidl_typesupport_c', 'rosidl_typesupport_fastrtps_c',
                 'rosidl_typesupport_introspection_c']:
        check(name)

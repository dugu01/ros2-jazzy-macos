from setuptools import setup

setup(
    name='greeting_py', version='0.1.0', packages=['greeting_py'],
    data_files=[('share/ament_index/resource_index/packages', ['resource/greeting_py']),
                ('share/greeting_py', ['package.xml'])],
    entry_points={'console_scripts': ['receiver = greeting_py.receiver:main']})

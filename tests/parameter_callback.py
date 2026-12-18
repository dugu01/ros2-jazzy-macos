"""Exercise the C++ pre-set vector update through the installed ROS service."""
from pathlib import Path
import secrets
import sys

from integration import environment, require, RMWS, ROOT, Trial


def client():
    import rclpy
    from rclpy.parameter import Parameter
    from rclpy.parameter_client import AsyncParameterClient

    rclpy.init()
    try:
        node = rclpy.create_node('callback_probe')
        try:
            remote = AsyncParameterClient(node, 'set_param_callback_node')
            require(remote.wait_for_services(timeout_sec=15), 'parameter service unavailable')

            def result(future):
                rclpy.spin_until_future_complete(node, future, timeout_sec=5)
                require(future.done(), 'parameter call timed out')
                return future.result()

            for value in (1.5, 2.0, 1.0):
                reply = result(remote.set_parameters_atomically([Parameter('param1', value=value)]))
                require(reply.result.successful, reply.result.reason)
                a, b = result(remote.get_parameters(['param1', 'param2'])).values
                require((a.double_value, b.double_value) == (value, 4.0),
                        'pre-set callback did not apply the dependent update')
                print(a.double_value, b.double_value)
        finally:
            node.destroy_node()
    finally:
        rclpy.shutdown()


def main():
    failures = []
    for rmw in RMWS:
        folder = ROOT / 'logs' / ('parameters-' + rmw + '-' + secrets.token_hex(4))
        folder.mkdir(parents=True)
        env = environment(rmw, folder, 52 + secrets.randbelow(22))
        trial = Trial(folder, env, None)
        try:
            with trial.command(str(ROOT / 'install/lib/demo_nodes_cpp/set_parameters_callback')):
                print(trial.run(sys.executable, str(Path(__file__).resolve()), 'client',
                                timeout=55))
            print('PASS', rmw)
        except Exception as exc:
            failures.append(rmw)
            print('FAIL', rmw, exc, folder)
    return int(bool(failures))


if __name__ == '__main__':
    if sys.argv[1:] == ['client']:
        client()
    else:
        sys.exit(main())

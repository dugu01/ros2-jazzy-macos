"""Exchange unique-topic samples across the two local DDS implementations."""
from itertools import permutations
import re
import secrets
from tempfile import TemporaryDirectory
from pathlib import Path

from integration import environment, require, RMWS, ROOT, Trial


def exchange(sender, receiver, tx, rx, domain):
    logs = ROOT / 'logs'
    logs.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=logs) as temp:
        sides = []
        for name, middleware in [('writer', sender), ('reader', receiver)]:
            directory = Path(temp) / name
            directory.mkdir()
            sides.append(Trial(directory, environment(middleware, directory, domain), None))
        writer, reader = sides
        writer.topic = reader.topic
        with reader.demo(rx, 'listener') as sub, writer.demo(tx, 'talker') as pub:
            received = sub.wait_text(r'I heard: \[Hello World: (\d+)\]', 3, seconds=35)
            sent = re.findall(r'Publishing: .Hello World: (\d+)', pub.output)
            require(received == sorted(set(received), key=int) and set(received) <= set(sent),
                    f'Unexpected counters {received}, sender logged {sent}')


def main():
    failed = 0
    domain = 40 + secrets.randbelow(24)
    for sender, receiver in permutations(RMWS):
        for tx, rx in [('cpp', 'py'), ('py', 'cpp')]:
            name = f'{sender} {tx} to {receiver} {rx}'
            try:
                exchange(sender, receiver, tx, rx, domain)
            except Exception as error:
                failed += 1
                print('FAIL', name, error, flush=True)
            else:
                print('PASS', name, flush=True)
    return int(failed != 0)


if __name__ == '__main__':
    raise SystemExit(main())

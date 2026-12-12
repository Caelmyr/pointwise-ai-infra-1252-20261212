"""Terminal entry for the strip imaging and carriage services."""
import argparse
import json
from pathlib import Path
import sys

from .console import dispatch, initialize, operations
from .http_api import server
from .scenario import bench, demo, fuzz
from .storage import database, InvalidOperation


def bounded(maximum):
    def parse(value):
        result = int(value)
        if not 1 <= result <= maximum:
            raise argparse.ArgumentTypeError(f'use an integer from 1 to {maximum}')
        return result
    return parse


def main(argv=None):
    parser = argparse.ArgumentParser(description='StripFocus contrast inspection')
    parser.add_argument('--db', default=':memory:')
    commands = parser.add_subparsers(required=True, dest='operation')
    for name in operations():
        commands.add_parser(name).add_argument('input', nargs='?', default='-', help='JSON file or - for stdin')
    commands.add_parser('demo').add_argument('--corrected', action='store_true')
    metrics = commands.add_parser('bench')
    metrics.add_argument('--width', type=bounded(4096), default=80)
    metrics.add_argument('--height', type=bounded(4096), default=20)
    metrics.add_argument('--rounds', type=bounded(30), default=3)
    partitions = commands.add_parser('fuzz')
    partitions.add_argument('--rounds', type=bounded(2000), default=24)
    partitions.add_argument('--seed', type=int, default=1746)
    listener = commands.add_parser('serve')
    listener.add_argument('--host', default='127.0.0.1')
    listener.add_argument('--port', type=bounded(65535), default=24930)
    args = parser.parse_args(argv)
    try:
        if args.operation == 'serve':
            if args.db == ':memory:':
                parser.error('serve needs a database path')
            with server(args.db, args.host, args.port) as httpd:
                try:
                    httpd.serve_forever()
                except KeyboardInterrupt:
                    pass
            return 0
        if args.operation == 'demo':
            result = demo(args.db, args.corrected)
        elif args.operation == 'bench':
            result = bench(args.width, args.height, args.rounds)
        elif args.operation == 'fuzz':
            result = fuzz(args.seed, args.rounds)
        else:
            text = sys.stdin.read() if args.input == '-' else Path(args.input).read_text(encoding='utf-8')
            with database(args.db) as connection:
                initialize(connection)
                result = dispatch(connection, args.operation, json.loads(text))
    except (InvalidOperation, OSError, ValueError) as failure:
        print(json.dumps({'error': str(failure), 'status': getattr(failure, 'status', 400)}), file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

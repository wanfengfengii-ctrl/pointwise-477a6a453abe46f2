import argparse
from functools import partial

from material.catalog import MaterialRecord
from output.current import watch
from output.history import read_end_boundary, read_history_through
from output.load import OpeningLoad, load_opening
from output.take import lookup_take_outcome, settle_take, take_opening, take_switch
from studio_db import CHANNELS, OPENING, OUTPUT_SCHEMA, RuleError, database, initialize_database, text
from studio_http import serve


def _source(body):
    payload = body.get('source')
    if not isinstance(payload, dict):
        raise RuleError('invalid_source')
    return MaterialRecord.from_payload(payload)


def _identity(data, channel):
    if data.get('channel') != channel:
        raise RuleError('wrong_output', 409)
    request = text(data.get('request'))
    if request == OPENING:
        raise RuleError('reserved_request')
    return text(data.get('lesson')), channel, request, text(data.get('target'))


def dispatch_output_request(path, channel, method, route, query, body):
    with database(path, write=method == 'POST') as connection:
        match method, route:
            case 'POST', '/load':
                lesson = text(body.get('lesson'))
                release = body.get('release')
                if type(release) is not int or release <= 0:
                    raise RuleError('invalid_release')
                load_opening(connection, OpeningLoad(lesson, channel, release, _source(body)))
                result = {'status': 'loaded', 'lesson': lesson, 'channel': channel}
            case 'POST', '/opening':
                result = take_opening(connection, text(body.get('lesson')), channel).payload()
            case 'POST', '/take':
                result = take_switch(connection, *_identity(body, channel), _source(body))
            case 'POST', '/settle':
                result = settle_take(connection, *_identity(body, channel))
            case 'GET', '/outcome':
                result = lookup_take_outcome(connection, *_identity(query, channel))
            case 'GET', '/watch':
                result = watch(connection, text(query.get('lesson')), channel)
            case 'GET', '/boundary':
                lesson = text(query.get('lesson'))
                result = {'lesson': lesson, 'channel': channel,
                          'through': read_end_boundary(connection, lesson, channel)}
            case 'GET', '/history':
                lesson = text(query.get('lesson'))
                try:
                    through = int(query.get('through', ''))
                except ValueError as error:
                    raise RuleError('invalid_boundary') from error
                if through <= 0:
                    raise RuleError('invalid_boundary')
                events = read_history_through(connection, lesson, channel, through)
                result = {'lesson': lesson, 'channel': channel, 'through': through,
                          'events': [event.payload() for event in events]}
            case _:
                raise RuleError('route_not_found', 404)
    return 200, result


def serve_output(path, channel, port):
    initialize_database(path, OUTPUT_SCHEMA)
    serve(port, partial(dispatch_output_request, path, channel))


def main():
    parser = argparse.ArgumentParser(description='Pottery class picture output')
    parser.add_argument('--db', required=True)
    parser.add_argument('--channel', required=True, choices=CHANNELS)
    parser.add_argument('--port', required=True, type=int)
    args = parser.parse_args()
    serve_output(args.db, args.channel, args.port)


if __name__ == '__main__':
    main()

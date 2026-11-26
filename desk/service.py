import argparse
import json
from dataclasses import asdict
from functools import partial
from pathlib import Path

from desk.close import close
from desk.sessions import start
from desk.status import switch_status
from desk.switches import switch
from material.catalog import find_material
from material.freeze import freeze_batch, load_frozen_batch
from material.intake import MaterialSubmission, submit_material
from pairing.candidates import generate_candidates
from pairing.releases import load_release, publish_pairs
from pairing.review import PairDecision, record_decision
from review.lookup import read_review
from review.sources import find_step_sources
from studio_db import DESK_SCHEMA, OPENING, RuleError, channel, database, initialize_database, text
from studio_http import loopback, output_client, serve

SAMPLE = Path(__file__).resolve().parents[1] / 'samples' / 'studio.json'


def initialize_sample(path):
    with database(path, write=True) as connection:
        row = connection.execute('SELECT release_id FROM initialized_samples WHERE sample = ?', ('studio-v1',)).fetchone()
        if row:
            return load_release(connection, row['release_id'])
        sample = json.loads(SAMPLE.read_text(encoding='utf-8'))
        batch = sample['batch']
        for material in sample['materials']:
            submit_material(connection, MaterialSubmission.from_payload({**material, 'batch': batch}))
        freeze_batch(connection, batch)
        for overhead, side in sample['approved_pairs']:
            record_decision(connection, PairDecision(batch, overhead, side, True))
        release = publish_pairs(connection, batch, sample['approved_pairs'])
        connection.execute('INSERT INTO initialized_samples VALUES (?, ?)', ('studio-v1', release.release_id))
        return release


def _release_id(value):
    if type(value) is str:
        try:
            value = int(value)
        except ValueError as error:
            raise RuleError('invalid_release') from error
    if type(value) is not int or value < 1:
        raise RuleError('invalid_release')
    return value


def _request_id(body):
    request = text(body.get('request'))
    if request == OPENING:
        raise RuleError('reserved_request')
    return request


def _preparation(path, method, route, query, body):
    with database(path, write=method == 'POST') as connection:
        match method, route:
            case 'POST', '/materials':
                return submit_material(connection, MaterialSubmission.from_payload(body)).payload()
            case 'GET', '/materials':
                item = find_material(connection, text(query.get('asset')))
                if item is None:
                    raise RuleError('material_not_found', 404)
                return item.payload()
            case 'POST', '/freeze':
                return freeze_batch(connection, body.get('batch')).payload()
            case 'GET', '/candidates':
                batch = load_frozen_batch(connection, text(query.get('batch')))
                return {'batch': batch.batch, 'candidates': [pair.payload() for pair in generate_candidates(batch)]}
            case 'POST', '/decisions':
                decision = PairDecision(body.get('batch'), body.get('overhead'), body.get('side'), body.get('approved'))
                return asdict(record_decision(connection, decision))
            case 'POST', '/releases':
                if 'pairs' in body and body['pairs'] is None:
                    raise RuleError('invalid_pair_selection')
                return publish_pairs(connection, body.get('batch'), body.get('pairs')).payload()
            case 'GET', '/releases':
                return load_release(connection, _release_id(query.get('release'))).payload()
    raise RuleError('route_not_found', 404)


def dispatch_desk_request(path, send, method, route, query, body):
    match method, route:
        case 'POST', '/sample':
            result = initialize_sample(path).payload()
        case 'POST', '/start':
            result = start(path, send, text(body.get('lesson')), _release_id(body.get('release')),
                           text(body.get('overhead')), text(body.get('side')))
        case 'POST', '/switch':
            result = switch(path, send, text(body.get('lesson')), _request_id(body),
                            channel(body.get('channel')), text(body.get('target')))
        case 'POST', '/status':
            settle = body.get('settle', False)
            if type(settle) is not bool:
                raise RuleError('invalid_settle')
            result = switch_status(path, send, text(body.get('lesson')), _request_id(body), settle=settle)
        case 'POST', '/close':
            result = close(path, send, text(body.get('lesson')))
        case 'GET', '/review' | '/review/sources':
            lesson = text(query.get('lesson'))
            step = text(query.get('step')) if route == '/review/sources' else None
            review = read_review(path, send, lesson)
            if review is None:
                result = {'status': 'not_ready', 'lesson': lesson}
            elif step is None:
                result = {'status': 'ready', **review.payload()}
            else:
                result = {'status': 'ready', 'review': review.review_id, 'step': step,
                          'sources': [asdict(item) for item in find_step_sources(review.sources, step)]}
        case _:
            result = _preparation(path, method, route, query, body)
    return 200, result


def serve_desk(path, port, overhead_port, side_port):
    initialize_database(path, DESK_SCHEMA)
    send = output_client({'overhead': loopback(overhead_port), 'side': loopback(side_port)})
    serve(port, partial(dispatch_desk_request, path, send))


def main():
    parser = argparse.ArgumentParser(description='Pottery class desk')
    parser.add_argument('--db', required=True)
    parser.add_argument('--port', required=True, type=int)
    parser.add_argument('--overhead-port', required=True, type=int)
    parser.add_argument('--side-port', required=True, type=int)
    args = parser.parse_args()
    serve_desk(args.db, args.port, args.overhead_port, args.side_port)


if __name__ == '__main__':
    main()

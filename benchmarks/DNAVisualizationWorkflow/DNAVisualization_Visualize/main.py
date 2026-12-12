from time import perf_counter_ns, time_ns
import base64
import json
import os
import logging

from google.cloud import storage
from dna_features_viewer import BiopythonTranslator


def handler(event, context):
    """Responds to any HTTP request.
    Args:
        request (flask.Request): HTTP request object.
    Returns:
        The response text or any set of values that can be turned into a
        Response object using
        `make_response <http://flask.pocoo.org/docs/1.0/api/#flask.Flask.make_response>`.
    """
    handler_entered_ns = perf_counter_ns()
    handler_entry_unix_ns = time_ns()
    routing_data = event['attributes']['routing']
    routing = routing_data[2]
    req_id = event['attributes']['reqID']

    data = json.loads(base64.b64decode(event['data']).decode('utf-8'))
    gen_file_name = data['genFileName']

    local_gen_filename = f'/tmp/genbank-{req_id}.gb'
    local_result_filename = f'/tmp/result-{req_id}.png'

    cli = storage.Client()
    bucket = cli.bucket('dna_visualization')
    blob = bucket.blob(f'gen_bank/{gen_file_name}')
    blob.download_to_filename(local_gen_filename)

    graphic_record = BiopythonTranslator().translate_record(local_gen_filename)
    ax, _ = graphic_record.plot(figure_width=10, strand_in_label_threshold=7)
    ax.figure.tight_layout()
    ax.figure.savefig(local_result_filename)

    blob = bucket.blob(f'result/{req_id}.png')
    blob.upload_from_filename(local_result_filename)

    os.remove(local_gen_filename)
    os.remove(local_result_filename)

    logging.warning(req_id)

    print(
        f"Handler entry: function=DNAVisualization_Visualize "
        f"reqID={event['attributes']['reqID']} T2_ns={handler_entered_ns}"
        f" handler_entry_unix_ns={handler_entry_unix_ns}"
        f" pubsub_publish_time={getattr(context, 'timestamp', 'unavailable')}"
        f" pubsub_message_id={getattr(context, 'event_id', 'unavailable')}",
        flush=True,
    )
    return {
        'message': f'uploaded to {req_id}'
    }

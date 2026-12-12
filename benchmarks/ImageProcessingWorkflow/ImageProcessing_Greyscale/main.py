from time import perf_counter_ns, time_ns
import base64
import datetime
import requests 
import logging
import uuid
from sys import getsizeof
from google.cloud import pubsub_v1
from google.cloud import datastore
import os
import json
from google.cloud import storage
from PIL import Image, ImageFilter
from time import time

batch_settings = pubsub_v1.types.BatchSettings(
    max_latency=0.001,  # default 10 ms
)
publisher = pubsub_v1.PublisherClient(batch_settings)
# Replace *** with your Google Cloud Project ID
PROJECT_ID = '***'
DSclient = datastore.Client()


def greyscale(event, context):
    handler_entered_ns = perf_counter_ns()
    handler_entry_unix_ns = time_ns()
    routingData = (event['attributes'])['routing']
    routing = routingData[5]
    fileName = (json.loads(base64.b64decode(event['data']).decode('utf-8')))['data']['imageName']
    message2send = ImageProcessing_Greyscale(fileName)
    # 0 for serverless, 1 for VM

    message_json = json.dumps({
      'data': {'imageName': message2send},
    })

    message_bytes = message_json.encode('utf-8')
    msgID = uuid.uuid4().hex


    if routing == "0":
        topic_path = publisher.topic_path(PROJECT_ID, 'ImageProcessing_Resize')
        publish_future = publisher.publish(topic_path, data=message_bytes, reqID = (event['attributes'])['reqID'],  publishTime = str(datetime.datetime.utcnow()), identifier = msgID, msgSize = str(getsizeof(message2send)), routing = routingData.encode('utf-8'))
        publish_future.result()
    else:
      vmNumber = ord(routing) - 64
      vmTopic = "vmTopic"+ str(vmNumber) 
      invokedFunction = "ImageProcessing_Resize"
      topic_path = publisher.topic_path(PROJECT_ID, vmTopic)
      publish_future = publisher.publish(topic_path, data=message_bytes, reqID = (event['attributes'])['reqID'], publishTime = str(datetime.datetime.utcnow()), identifier = msgID, msgSize = str(getsizeof(message2send)), invokedFunction = invokedFunction, routing = routingData.encode('utf-8'))
      publish_future.result()
    logging.warning((event['attributes'])['reqID'])
    print(
        f"Handler entry: function=ImageProcessing_Greyscale "
        f"reqID={event['attributes']['reqID']} T2_ns={handler_entered_ns}"
        f" handler_entry_unix_ns={handler_entry_unix_ns}"
        f" pubsub_publish_time={getattr(context, 'timestamp', 'unavailable')}"
        f" pubsub_message_id={getattr(context, 'event_id', 'unavailable')}",
        flush=True,
    )


def ImageProcessing_Greyscale(fileName):
    storage_client = storage.Client()
    bucket = storage_client.bucket("serverless-research-espol-imageprocessingworkflowstorage")
    blob = bucket.blob(fileName)
    blob.download_to_filename("/tmp/"+fileName)
    image = Image.open("/tmp/"+fileName)
    img = image.convert('L')
    path = "/tmp/" + "gray-scale-" + fileName
    img.save(path)
    upPath = "gray-scale-" + fileName
    resblob = bucket.blob(upPath)
    resblob.upload_from_filename(path)
    os.remove(path)
    os.remove("/tmp/"+fileName)
    message2send = upPath
    return message2send
    

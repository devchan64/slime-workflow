REQUEST = 'request.json'
STATE = 'status.json'
STOP = 'cancel.requested'
LOCK = 'worker.lock'
LOG = 'worker.log'
RUNNING, DONE, FAILED, CANCELED = 'running', 'completed', 'failed', 'cancelled'
CHUNK = 3 * 1024 * 1024

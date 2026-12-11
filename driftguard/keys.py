"""Redis key / stream names — the wire contract between planes."""

FEATURE_STREAM = "feature_stream"
LABEL_STREAM = "label_stream"
PIPELINE_EVENTS = "pipeline_events"
PIPELINE_PUBSUB = "pipeline_events:pubsub"
MONITOR_GROUP = "drift_monitor"

RETRAIN_LOCK = "retraining_lock"
ACTIVE_VERSION = "driftguard:active_version"
LAST_DEPLOY_TS = "driftguard:last_deploy_ts"
PIPELINE_STATE = "driftguard:pipeline_state"
DRIFT_LATEST = "driftguard:drift:latest"
DRIFT_HISTORY = "driftguard:drift:history:{feature}"
LABEL_KEY = "driftguard:label:{request_id}"
PRED_KEY = "driftguard:pred:{request_id}"
FEEDBACK_RECENT = "driftguard:feedback:recent"
LAST_TRAIN_RUN = "driftguard:last_train_run"


def drift_history_key(feature: str) -> str:
    return DRIFT_HISTORY.format(feature=feature)


def label_key(request_id: str) -> str:
    return LABEL_KEY.format(request_id=request_id)


def pred_key(request_id: str) -> str:
    return PRED_KEY.format(request_id=request_id)

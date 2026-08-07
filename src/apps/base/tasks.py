from config.celery import app


@app.task
def test_celery():
    return "Celery is working!"

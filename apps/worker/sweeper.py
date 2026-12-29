import time

from worker import cleanup_expired, recover_stale_jobs


def run() -> None:
    while True:
        recover_stale_jobs()
        cleanup_expired()
        time.sleep(60)


if __name__ == "__main__":
    run()

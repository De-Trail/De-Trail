"""Service entrypoint: configuration check or the asynchronous Redis worker."""
import argparse
import json
import logging
from app_config import AppConfig
from bootstrap import build_redis_narration_worker
from photos.mock_image import prepare_mock_image_url

def main() -> None:
    parser = argparse.ArgumentParser(description='De-Trail AI Redis service')
    parser.add_argument('--check-config', action='store_true',
                        help='Validate settings without contacting providers or printing secrets')
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        config = AppConfig()
        config.validate_runtime()
        if not config.ai_run_stream_worker:
            raise ValueError('AI stream worker disabled by AI_RUN_STREAM_WORKER')
    except ValueError as exc:
        parser.exit(2, f'Configuration error: {exc}\n')
    summary = json.dumps(config.public_summary())
    if args.check_config:
        print('Configuration valid: ' + summary)
        return
    config = config.model_copy(update={'ai_mock_image_url': prepare_mock_image_url(config.ai_mock_image_url)})
    logging.getLogger(__name__).info('Starting AI service: %s', summary)
    build_redis_narration_worker(config).run()

if __name__ == '__main__':
    main()

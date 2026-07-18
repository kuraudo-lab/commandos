from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Any

from agents.orchestrator.commander import CommanderReviewWorkflow, OperationsExecutionWorkflow
from agents.orchestrator.communications import CommunicationsWorkflow
from agents.orchestrator.config import load_orchestrator_config
from agents.orchestrator.detector import IncidentDetector
from agents.orchestrator.investigation import InvestigationWorkflow
from agents.orchestrator.kubernetes import KubectlKubernetesReader
from agents.orchestrator.llm import (
    CommunicationsAdvisor,
    InvestigationAdvisor,
    InvestigationProposal,
    OpenAiCommunicationsAdvisor,
    OpenAiInvestigationAdvisor,
    PublicStatusUpdate,
)
from agents.orchestrator.orchestrator import OrchestratorLoop
from agents.orchestrator.prometheus import HttpPrometheusAlerts
from agents.orchestrator.records import HttpRecordServiceClient
from agents.orchestrator.recovery import KubectlRecoveryExecutor


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the incident orchestrator")
    subparsers = parser.add_subparsers(dest="command", required=True)

    agent = subparsers.add_parser(
        "agent",
        help="run the full incident orchestrator polling agent",
    )
    agent.add_argument(
        "--config",
        type=Path,
        default=Path("agents/config/local.yaml"),
        help="environment overlay YAML path",
    )
    agent.add_argument(
        "--record-service-url",
        default="http://127.0.0.1:8090",
        help="incident record service base URL",
    )
    agent.add_argument(
        "--prometheus-url",
        default="http://127.0.0.1:9090",
        help="Prometheus base URL",
    )
    agent.add_argument(
        "--env-file",
        type=Path,
        default=Path("agents/.env"),
        help="optional env file containing OpenAI-compatible model settings",
    )
    agent.add_argument(
        "--poll-interval-seconds",
        type=float,
        default=5.0,
        help="seconds between orchestrator loop passes",
    )
    agent.add_argument(
        "--scrape-wait-seconds",
        type=float,
        default=35.0,
        help="seconds to wait before checking Prometheus after approved execution",
    )
    agent.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="orchestrator log level",
    )
    agent.add_argument(
        "--no-color",
        action="store_true",
        help="disable ANSI colors in log output",
    )

    detect = subparsers.add_parser(
        "detect",
        help="run one Prometheus alert-backed incident detection pass",
    )
    detect.add_argument(
        "--config",
        type=Path,
        default=Path("agents/config/local.yaml"),
        help="environment overlay YAML path",
    )
    detect.add_argument(
        "--record-service-url",
        default="http://127.0.0.1:8090",
        help="incident record service base URL",
    )
    detect.add_argument(
        "--prometheus-url",
        default="http://127.0.0.1:9090",
        help="Prometheus base URL",
    )
    detect.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="orchestrator log level",
    )
    detect.add_argument(
        "--no-color",
        action="store_true",
        help="disable ANSI colors in log output",
    )
    investigate = subparsers.add_parser(
        "investigate",
        help="run one investigation pass for triggered incidents",
    )
    investigate.add_argument(
        "--config",
        type=Path,
        default=Path("agents/config/local.yaml"),
        help="environment overlay YAML path",
    )
    investigate.add_argument(
        "--record-service-url",
        default="http://127.0.0.1:8090",
        help="incident record service base URL",
    )
    investigate.add_argument(
        "--env-file",
        type=Path,
        default=Path("agents/.env"),
        help="optional env file containing OpenAI-compatible model settings",
    )
    investigate.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="orchestrator log level",
    )
    investigate.add_argument(
        "--no-color",
        action="store_true",
        help="disable ANSI colors in log output",
    )

    review = subparsers.add_parser(
        "review",
        help="run one incident commander review pass",
    )
    review.add_argument(
        "--record-service-url",
        default="http://127.0.0.1:8090",
        help="incident record service base URL",
    )
    review.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="orchestrator log level",
    )
    review.add_argument(
        "--no-color",
        action="store_true",
        help="disable ANSI colors in log output",
    )

    operate = subparsers.add_parser(
        "operate",
        help="run one approved operations execution and monitoring pass",
    )
    operate.add_argument(
        "--config",
        type=Path,
        default=Path("agents/config/local.yaml"),
        help="environment overlay YAML path",
    )
    operate.add_argument(
        "--record-service-url",
        default="http://127.0.0.1:8090",
        help="incident record service base URL",
    )
    operate.add_argument(
        "--prometheus-url",
        default="http://127.0.0.1:9090",
        help="Prometheus base URL",
    )
    operate.add_argument(
        "--scrape-wait-seconds",
        type=float,
        default=35.0,
        help="seconds to wait before checking Prometheus after execution",
    )
    operate.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="orchestrator log level",
    )
    operate.add_argument(
        "--no-color",
        action="store_true",
        help="disable ANSI colors in log output",
    )

    return parser.parse_args()


def main() -> int:
    args = parse_args()
    configure_logging(args.log_level, use_color=not args.no_color)
    if args.command == "agent":
        loop = build_agent_loop(args)
        try:
            loop.run_forever()
        except KeyboardInterrupt:
            logging.getLogger(__name__).info("orchestrator.loop.stop reason=keyboard_interrupt")
        return 0
    if args.command == "detect":
        config = load_orchestrator_config(args.config)
        detector = IncidentDetector(
            config=config,
            prometheus=HttpPrometheusAlerts(args.prometheus_url),
            records=HttpRecordServiceClient(args.record_service_url),
        )
        results = detector.detect_once()
        for result in results:
            incident_id = f" incident_id={result.incident_id}" if result.incident_id else ""
            state = "active" if result.active else "inactive"
            print(f"{state}: {result.incident_type_id}:{incident_id} {result.message}")
        return 0
    if args.command == "investigate":
        config = load_orchestrator_config(args.config)
        context = config.get("environment", {}).get("kubernetes", {}).get("context", "")
        workflow = InvestigationWorkflow(
            config=config,
            records=HttpRecordServiceClient(args.record_service_url),
            kubernetes=KubectlKubernetesReader(context=context),
            advisor=OpenAiInvestigationAdvisor.from_env(args.env_file),
        )
        results = workflow.run_once()
        for result in results:
            incident_id = f" incident_id={result.incident_id}" if result.incident_id else ""
            state = "processed" if result.processed else "skipped"
            print(f"{state}:{incident_id} {result.message}")
        return 0
    if args.command == "review":
        workflow = CommanderReviewWorkflow(
            records=HttpRecordServiceClient(args.record_service_url),
        )
        results = workflow.run_once()
        for result in results:
            incident_id = f" incident_id={result.incident_id}" if result.incident_id else ""
            state = "processed" if result.processed else "skipped"
            print(f"{state}:{incident_id} {result.message}")
        return 0
    if args.command == "operate":
        config = load_orchestrator_config(args.config)
        context = config.get("environment", {}).get("kubernetes", {}).get("context", "")
        workflow = OperationsExecutionWorkflow(
            config=config,
            records=HttpRecordServiceClient(args.record_service_url),
            prometheus=HttpPrometheusAlerts(args.prometheus_url),
            recovery=KubectlRecoveryExecutor(context=context),
            scrape_wait_seconds=args.scrape_wait_seconds,
        )
        results = workflow.run_once()
        for result in results:
            incident_id = f" incident_id={result.incident_id}" if result.incident_id else ""
            state = "processed" if result.processed else "skipped"
            print(f"{state}:{incident_id} {result.message}")
        return 0
    return 1


def build_agent_loop(args: argparse.Namespace) -> OrchestratorLoop:
    config = load_orchestrator_config(args.config)
    records = HttpRecordServiceClient(args.record_service_url)
    prometheus = HttpPrometheusAlerts(args.prometheus_url)
    context = config.get("environment", {}).get("kubernetes", {}).get("context", "")
    return OrchestratorLoop(
        detector=IncidentDetector(
            config=config,
            prometheus=prometheus,
            records=records,
        ),
        investigation=InvestigationWorkflow(
            config=config,
            records=records,
            kubernetes=KubectlKubernetesReader(context=context),
            advisor=LazyInvestigationAdvisor(args.env_file),
        ),
        review=CommanderReviewWorkflow(records=records),
        operations=OperationsExecutionWorkflow(
            config=config,
            records=records,
            prometheus=prometheus,
            recovery=KubectlRecoveryExecutor(context=context),
            scrape_wait_seconds=args.scrape_wait_seconds,
        ),
        communications=CommunicationsWorkflow(
            records=records,
            advisor=LazyCommunicationsAdvisor(args.env_file),
        ),
        poll_interval_seconds=args.poll_interval_seconds,
    )


def configure_logging(level: str, use_color: bool = True) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(
        LevelColorFormatter(
            "%(asctime)s %(levelname)s %(name)s %(message)s",
            use_color=use_color and sys.stderr.isatty(),
        )
    )
    logging.basicConfig(
        level=getattr(logging, level),
        handlers=[handler],
        force=True,
    )


class LevelColorFormatter(logging.Formatter):
    COLORS = {
        logging.DEBUG: "\033[36m",
        logging.INFO: "\033[32m",
        logging.WARNING: "\033[33m",
        logging.ERROR: "\033[31m",
        logging.CRITICAL: "\033[1;31m",
    }
    RESET = "\033[0m"

    def __init__(self, fmt: str, use_color: bool) -> None:
        super().__init__(fmt)
        self.use_color = use_color

    def format(self, record: logging.LogRecord) -> str:
        original_levelname = record.levelname
        if self.use_color:
            color = self.COLORS.get(record.levelno)
            if color:
                record.levelname = f"{color}{record.levelname}{self.RESET}"
        try:
            return super().format(record)
        finally:
            record.levelname = original_levelname


class LazyInvestigationAdvisor(InvestigationAdvisor):
    def __init__(self, env_file: Path) -> None:
        self.env_file = env_file
        self._delegate: InvestigationAdvisor | None = None

    def propose(self, prompt_payload: dict[str, Any]) -> InvestigationProposal:
        if self._delegate is None:
            self._delegate = OpenAiInvestigationAdvisor.from_env(self.env_file)
        return self._delegate.propose(prompt_payload)


class LazyCommunicationsAdvisor(CommunicationsAdvisor):
    def __init__(self, env_file: Path) -> None:
        self.env_file = env_file
        self._delegate: CommunicationsAdvisor | None = None

    def draft_public_update(self, prompt_payload: dict[str, Any]) -> PublicStatusUpdate:
        if self._delegate is None:
            self._delegate = OpenAiCommunicationsAdvisor.from_env(self.env_file)
        return self._delegate.draft_public_update(prompt_payload)


if __name__ == "__main__":
    raise SystemExit(main())

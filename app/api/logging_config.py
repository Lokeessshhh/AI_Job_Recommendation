"""
Production Logging Configuration
Structured JSON logging with correlation IDs, request tracing, and multiple handlers.
"""

import json
import logging
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# ──────────────────────────────────────────────────────────────────────────────
# LOG DIRECTORY
# ──────────────────────────────────────────────────────────────────────────────
LOG_DIR = Path(__file__).parent.parent.parent / "logs"
LOG_DIR.mkdir(exist_ok=True)

LOG_FILE = LOG_DIR / "app.log"
ERROR_LOG = LOG_DIR / "error.log"
ACCESS_LOG = LOG_DIR / "access.log"

# ──────────────────────────────────────────────────────────────────────────────
# FORMATTERS
# ──────────────────────────────────────────────────────────────────────────────
class JSONFormatter(logging.Formatter):
    """Structured JSON formatter for production logging."""
    
    def __init__(self, service_name: str = "jobai-pro"):
        super().__init__()
        self.service_name = service_name
    
    def format(self, record: logging.LogRecord) -> str:
        log_data: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "service": self.service_name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }
        
        # Add correlation ID if present
        if hasattr(record, "correlation_id"):
            log_data["correlation_id"] = record.correlation_id
        
        # Add extra fields
        if hasattr(record, "extra"):
            log_data["extra"] = record.extra
        
        # Add exception info
        if record.exc_info and record.exc_info[0]:
            log_data["exception"] = {
                "type": record.exc_info[0].__name__,
                "message": str(record.exc_info[1]),
                "traceback": self.formatException(record.exc_info),
            }
        
        # Add request info if present
        if hasattr(record, "request_id"):
            log_data["request_id"] = record.request_id
        if hasattr(record, "method"):
            log_data["method"] = record.method
        if hasattr(record, "path"):
            log_data["path"] = record.path
        if hasattr(record, "status_code"):
            log_data["status_code"] = record.status_code
        if hasattr(record, "duration_ms"):
            log_data["duration_ms"] = record.duration_ms
        
        return json.dumps(log_data, default=str)


class ConsoleFormatter(logging.Formatter):
    """Human-readable console formatter with colors."""
    
    COLORS = {
        "DEBUG": "\033[36m",      # Cyan
        "INFO": "\033[32m",       # Green
        "WARNING": "\033[33m",    # Yellow
        "ERROR": "\033[31m",      # Red
        "CRITICAL": "\033[35m",   # Magenta
    }
    RESET = "\033[0m"
    
    def format(self, record: logging.LogRecord) -> str:
        color = self.COLORS.get(record.levelname, "")
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        name = record.name
        message = record.getMessage()
        
        # Truncate message if too long
        if len(message) > 150:
            message = message[:147] + "..."
        
        log_line = f"{self.RESET}{timestamp}{self.RESET} | {color}{record.levelname:<8}{self.RESET} | {name:<25} | {message}"
        
        if record.exc_info and record.exc_info[0]:
            log_line += f"\n{self.formatException(record.exc_info)}"
        
        return log_line

# ──────────────────────────────────────────────────────────────────────────────
# HANDLERS
# ──────────────────────────────────────────────────────────────────────────────
def create_json_file_handler(log_file: Path, level: int = logging.INFO) -> logging.FileHandler:
    """Create a JSON file handler with rotation."""
    from logging.handlers import RotatingFileHandler
    
    handler = RotatingFileHandler(
        log_file,
        maxBytes=10 * 1024 * 1024,  # 10 MB
        backupCount=5,
        encoding="utf-8",
    )
    handler.setLevel(level)
    handler.setFormatter(JSONFormatter())
    return handler


def create_console_handler(level: int = logging.INFO) -> logging.StreamHandler:
    """Create a colored console handler."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(level)
    handler.setFormatter(ConsoleFormatter())
    return handler

# ──────────────────────────────────────────────────────────────────────────────
# LOGGING SETUP
# ──────────────────────────────────────────────────────────────────────────────
def setup_logging(
    level: int = logging.INFO,
    log_to_file: bool = True,
    log_to_console: bool = True,
    json_format: bool = True,
) -> None:
    """
    Configure production-grade logging.
    
    Args:
        level: Logging level (default: INFO)
        log_to_file: Enable file logging
        log_to_console: Enable console logging
        json_format: Use JSON format for file logs
    """
    # Root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    
    # Remove existing handlers
    root_logger.handlers.clear()
    
    # Console handler
    if log_to_console:
        console_handler = create_console_handler(level)
        root_logger.addHandler(console_handler)
    
    # File handlers
    if log_to_file:
        # Main log file
        main_handler = create_json_file_handler(LOG_FILE, level)
        root_logger.addHandler(main_handler)
        
        # Error log file (errors and above only)
        error_handler = create_json_file_handler(ERROR_LOG, logging.ERROR)
        root_logger.addHandler(error_handler)
        
        # Access log file (INFO only for request logging)
        access_handler = create_json_file_handler(ACCESS_LOG, logging.INFO)
        access_handler.addFilter(logging.Filter("jobai.access"))
        root_logger.addHandler(access_handler)
    
    # Set third-party loggers to WARNING
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("watchfiles").setLevel(logging.WARNING)
    
    # Log startup
    app_logger = logging.getLogger(__name__)
    app_logger.info(
        "Logging initialized",
        extra={
            "extra": {
                "level": logging.getLevelName(level),
                "log_dir": str(LOG_DIR),
                "log_file": str(LOG_FILE),
                "error_log": str(ERROR_LOG),
            }
        },
    )


def get_logger(name: str) -> logging.LoggerAdapter:
    """
    Get a logger with correlation ID support.
    
    Usage:
        logger = get_logger(__name__)
        logger.info("Processing started", extra={"user_id": "123"})
    """
    base_logger = logging.getLogger(name)
    
    class ContextLogger(logging.LoggerAdapter):
        def process(self, msg: str, kwargs: dict) -> tuple[str, dict]:
            # Add timestamp to extra
            kwargs.setdefault("extra", {})["timestamp"] = datetime.now(timezone.utc).isoformat()
            return msg, kwargs
    
    return ContextLogger(base_logger, {})


# ──────────────────────────────────────────────────────────────────────────────
# REQUEST LOGGING MIDDLEWARE HELPER
# ──────────────────────────────────────────────────────────────────────────────
def log_request(
    method: str,
    path: str,
    status_code: int,
    duration_ms: float,
    correlation_id: str,
    level: int = logging.INFO,
) -> None:
    """Log an HTTP request with timing and correlation ID."""
    access_logger = logging.getLogger("jobai.access")
    
    extra = {
        "method": method,
        "path": path,
        "status_code": status_code,
        "duration_ms": round(duration_ms, 2),
        "correlation_id": correlation_id,
    }
    
    if status_code >= 500:
        access_logger.error(
            f"{method} {path} {status_code} {duration_ms:.2f}ms",
            extra={"extra": extra},
        )
    elif status_code >= 400:
        access_logger.warning(
            f"{method} {path} {status_code} {duration_ms:.2f}ms",
            extra={"extra": extra},
        )
    else:
        access_logger.info(
            f"{method} {path} {status_code} {duration_ms:.2f}ms",
            extra={"extra": extra},
        )


def log_error(
    error: Exception,
    correlation_id: str,
    context: dict[str, Any] | None = None,
) -> None:
    """Log an error with full traceback and context."""
    error_logger = logging.getLogger(__name__)
    
    extra = {
        "correlation_id": correlation_id,
        "error_type": type(error).__name__,
        "error_message": str(error),
        "traceback": traceback.format_exc(),
    }
    
    if context:
        extra["context"] = context
    
    error_logger.error(
        f"Unhandled error: {error}",
        exc_info=True,
        extra={"extra": extra},
    )


def log_function_entry(logger: logging.Logger, func_name: str, **kwargs: Any) -> None:
    """Log function entry with parameters."""
    safe_kwargs = {k: str(v)[:100] for k, v in kwargs.items()}
    logger.debug(
        f"→ {func_name}()",
        extra={"extra": {"function": func_name, "params": safe_kwargs}},
    )


def log_function_exit(logger: logging.Logger, func_name: str, result: Any = None, duration_ms: float | None = None) -> None:
    """Log function exit with result and duration."""
    extra = {"function": func_name}
    if duration_ms is not None:
        extra["duration_ms"] = round(duration_ms, 2)
    if result is not None:
        extra["result_type"] = type(result).__name__
    
    logger.debug(
        f"← {func_name}() [{duration_ms:.1f}ms]" if duration_ms else f"← {func_name}()",
        extra={"extra": extra},
    )

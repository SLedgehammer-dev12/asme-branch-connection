"""
Project Logbook Manager
This module handles saving and loading logbook data to/from JSON files.
"""

import json
import math
import os
import shutil
import sys
import tempfile
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

from logs.logbook_structure import (
    LogEntry, 
    Logbook, 
    create_log_entry,
    append_to_logbook,
    get_logbook_summary,
    get_empty_logbook
)

# Default log file path
DEFAULT_LOG_FILE = "logs/project_logbook.json"


def _is_valid_entry(entry: Any) -> bool:
    """Validate minimal logbook entry schema to prevent UI crashes on corrupt imports."""
    if not isinstance(entry, dict):
        return False
    ts = entry.get("timestamp")
    status = entry.get("status")
    if not isinstance(ts, str) or len(ts) < 10 or not isinstance(status, str) or not status:
        return False
    for num_key in ("pressure", "design_temp"):
        val = entry.get(num_key)
        if isinstance(val, bool):
            return False
        try:
            if not math.isfinite(float(val)):
                return False
        except (TypeError, ValueError):
            return False
    return True

class LogbookManager:
    """
    Manages the project logbook for storing historical run data.
    100% Standalone and resilient to missing files/directories.
    """
    
    def __init__(self, log_file: str = DEFAULT_LOG_FILE):
        """
        Initialize the logbook manager.
        
        Args:
            log_file: Path to the log file (default: logs/project_logbook.json)
        """
        self.log_file = self._resolve_log_path(log_file)
        self.logbook: Optional[Logbook] = None
        self._ensure_log_file_exists()

    def _resolve_log_path(self, path: str) -> str:
        """
        Resolves a safe writable path for the logbook.
        In frozen PyInstaller builds, defaults to user home so history persists outside temp dirs.
        """
        if getattr(sys, "frozen", False) and path == DEFAULT_LOG_FILE:
            user_dir = os.path.expanduser("~/.asme_pipeline_designer")
            try:
                os.makedirs(user_dir, exist_ok=True)
                return os.path.join(user_dir, "project_logbook.json")
            except OSError:
                return path
        try:
            abs_path = os.path.abspath(path)
            log_dir = os.path.dirname(abs_path)
            if log_dir:
                os.makedirs(log_dir, exist_ok=True)
            return abs_path
        except (OSError, PermissionError):
            user_dir = os.path.expanduser("~/.asme_pipeline_designer")
            try:
                os.makedirs(user_dir, exist_ok=True)
                return os.path.join(user_dir, "project_logbook.json")
            except Exception:
                return path
    
    def _ensure_log_file_exists(self) -> None:
        """
        Ensure the log file exists, creating it if necessary.
        """
        if not os.path.exists(self.log_file):
            self.logbook = get_empty_logbook()
            self._save_logbook()
        else:
            self._load_logbook()
    
    def _load_logbook(self) -> None:
        """
        Load the logbook from the JSON file safely.
        Backs up corrupt JSON files to `.corrupt` before resetting.
        """
        if os.path.exists(self.log_file):
            try:
                with open(self.log_file, 'r', encoding='utf-8') as f:
                    loaded = json.load(f)
                if not isinstance(loaded, dict) or not isinstance(loaded.get("run_history"), list):
                    raise ValueError("Invalid logbook JSON schema")
                loaded["run_history"] = [e for e in loaded["run_history"] if _is_valid_entry(e)]
                loaded["total_runs"] = len(loaded["run_history"])
                self.logbook = loaded
            except (json.JSONDecodeError, ValueError, OSError, IOError) as e:
                logger.warning("Could not parse logbook from %s: %s. Initializing empty.", self.log_file, e)
                if isinstance(e, (json.JSONDecodeError, ValueError)):
                    try:
                        shutil.copy2(self.log_file, f"{self.log_file}.corrupt")
                    except OSError:
                        pass
                self.logbook = get_empty_logbook()
        else:
            self.logbook = get_empty_logbook()

    def _save_logbook(self) -> None:
        """
        Save the logbook atomically via temp file + fsync + os.replace.
        """
        if self.logbook is not None:
            tmp_path = None
            try:
                payload = json.dumps(self.logbook, indent=2, ensure_ascii=False)
                abs_target = os.path.abspath(self.log_file)
                log_dir = os.path.dirname(abs_target) or "."
                os.makedirs(log_dir, exist_ok=True)
                with tempfile.NamedTemporaryFile(
                    "w", dir=log_dir, delete=False, encoding="utf-8", prefix=".logbook_", suffix=".tmp"
                ) as tmp:
                    tmp_path = tmp.name
                    tmp.write(payload)
                    tmp.flush()
                    os.fsync(tmp.fileno())
                os.replace(tmp_path, abs_target)
            except (OSError, IOError, PermissionError, TypeError, ValueError) as e:
                if tmp_path and os.path.exists(tmp_path):
                    try:
                        os.unlink(tmp_path)
                    except OSError:
                        pass
                logger.warning("Notice: Logbook file could not be persisted to disk (%s): %s", self.log_file, e)
    
    def load(self) -> Logbook:
        """
        Load the logbook from the JSON file.
        
        Returns:
            The loaded logbook dictionary
        """
        self._load_logbook()
        return self.logbook
    
    def save(self) -> None:
        """
        Save the logbook to the JSON file.
        """
        if self.logbook is not None:
            self._save_logbook()
    
    def add_run(self, design_temp: float, pressure: float, pressure_unit: str,
                design_factors: Dict[str, float], corrosion_allowance: float,
                run_fitting_data: Dict[str, Any], branch_fitting_data: Dict[str, Any],
                analysis_result: Dict[str, Any], status: str) -> LogEntry:
        """
        Add a new run entry to the logbook.
        
        Args:
            design_temp: Design temperature in Celsius
            pressure: Design pressure in MPa
            pressure_unit: Pressure unit string
            design_factors: Dictionary of design factors (F, E, T)
            corrosion_allowance: Corrosion allowance in mm
            run_fitting_data: Run pipe fitting data
            branch_fitting_data: Branch fitting data
            analysis_result: Complete analysis result from engine
            status: Analysis status (OK, WARNING, ERROR)
        
        Returns:
            The newly created log entry
        """
        if os.path.exists(self.log_file):
            self._load_logbook()
        elif self.logbook is None:
            self.logbook = get_empty_logbook()
        entry = create_log_entry(
            design_temp=design_temp,
            pressure=pressure,
            pressure_unit=pressure_unit,
            design_factors=design_factors,
            corrosion_allowance=corrosion_allowance,
            run_fitting_data=run_fitting_data,
            branch_fitting_data=branch_fitting_data,
            analysis_result=analysis_result,
            status=status
        )
        self.logbook = append_to_logbook(self.logbook, entry)
        self._save_logbook()
        return entry
    
    def get_summary(self) -> Dict[str, Any]:
        """
        Get a summary of the logbook.
        
        Returns:
            A summary dictionary with statistics
        """
        if self.logbook is None:
            self._load_logbook()
        return get_logbook_summary(self.logbook)
    
    def get_recent_runs(self, limit: int = 10) -> List[LogEntry]:
        """
        Get the most recent runs from the logbook.
        
        Args:
            limit: Maximum number of recent runs to return (default: 10)
        
        Returns:
            List of recent log entries
        """
        if self.logbook is None:
            self._load_logbook()
        if limit is None or limit <= 0:
            return []
        recent = self.logbook["run_history"][-limit:] if self.logbook["run_history"] else []
        return recent
    
    def get_all_runs(self) -> List[LogEntry]:
        """
        Get all runs from the logbook.
        
        Returns:
            List of all log entries
        """
        if self.logbook is None:
            self._load_logbook()
        return self.logbook["run_history"]
    
    def get_entry_count(self) -> int:
        """
        Get the total number of entries in the logbook.
        
        Returns:
            int: Number of entries.
        """
        if self.logbook is None:
            self._load_logbook()
        return len(self.logbook.get("run_history", []))

    def clear(self) -> bool:
        """
        Clear the logbook and reset it to empty state.

        Returns:
            bool: True if the operation succeeded.
        """
        if self.logbook is None:
            self._load_logbook()
        self.logbook = get_empty_logbook()
        self._save_logbook()
        return True
    
    def export_to_file(self, output_path: str) -> bool:
        """
        Export the logbook to a separate JSON file.
        
        Args:
            output_path: Path to the output file

        Returns:
            bool: True if exported successfully.
        """
        try:
            parent = os.path.dirname(output_path)
            if parent:
                os.makedirs(parent, exist_ok=True)
            payload = json.dumps(self.logbook, indent=2, ensure_ascii=False)
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(payload)
            return True
        except (OSError, TypeError, ValueError) as e:
            logger.error("Error exporting logbook: %s", e)
            return False

    def merge_entries(self, entries: List[LogEntry]) -> bool:
        """
        Merge a list of validated imported entries into the current logbook.
        """
        if not isinstance(entries, list):
            return False
        valid_entries = [e for e in entries if _is_valid_entry(e)]
        if not valid_entries and entries:
            return False
        if os.path.exists(self.log_file):
            self._load_logbook()
        elif self.logbook is None:
            self.logbook = get_empty_logbook()
        self.logbook["run_history"].extend(valid_entries)
        self.logbook["total_runs"] = len(self.logbook["run_history"])
        self.logbook["last_updated"] = datetime.now().isoformat()
        self._save_logbook()
        return True

    def import_from_file(self, input_path: str) -> bool:
        """
        Import logbook data from a JSON file with schema validation.
        """
        if not os.path.exists(input_path):
            logger.error("File not found: %s", input_path)
            return False

        try:
            with open(input_path, 'r', encoding='utf-8') as f:
                imported_data = json.load(f)
            if isinstance(imported_data, dict) and isinstance(imported_data.get("run_history"), list):
                entries = imported_data["run_history"]
            elif isinstance(imported_data, list):
                entries = imported_data
            else:
                return False
            return self.merge_entries(entries)
        except (json.JSONDecodeError, OSError) as e:
            logger.error("Error importing logbook: %s", e)
            return False

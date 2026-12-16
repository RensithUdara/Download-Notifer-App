import utils.net
import utils.clients
import utils.http_session
import utils.transport
import utils.session
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import os
import time
import math
import threading
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
import pygame # Used for playing alarm sounds
import json
import requests
from urllib.parse import urlparse
import re
import sqlite3 # Added for potential Telegram DB access, though highly experimental
import sys
from pathlib import Path
from datetime import datetime
import webbrowser
import hashlib

# --- Configuration ---
# Default download directory (can be changed by user)
# This is a common path for Windows downloads.
DEFAULT_DOWNLOAD_DIR = os.path.join(os.path.expanduser("~"), "Downloads")
# Pygame supports both WAV and MP3.
# Make sure you have an alarm.wav or alarm.mp3 file in the same directory as this script.
ALARM_SOUND_FILE = "alarm.wav" # You can change this to "alarm.mp3" if you prefer

# File size thresholds for notifications (in MB)
MIN_FILE_SIZE_MB = 1  # Only notify for files larger than 1MB
MAX_PROCESSING_TIME = 300  # Maximum time to wait for a file to complete (5 minutes)

# UI Configuration
APP_VERSION = "2.0.0"
WINDOW_MIN_WIDTH = 800
WINDOW_MIN_HEIGHT = 600
SETTINGS_FILE = "settings.json"

# --- Enhanced Creative Theme Configuration ---
CREATIVE_THEMES = {
    "ocean": {
        "name": "Ocean Breeze",
        "bg": "#0d1b2a", "fg": "#ffffff", "secondary_bg": "#1b263b",
        "accent": "#00b4d8", "accent_hover": "#0096c7", "danger": "#e63946",
        "danger_hover": "#d00000", "warning": "#f77f00", "info": "#00b4d8",
        "success": "#06ffa5", "text_bg": "#1e3a5f", "text_fg": "#ffffff",
        "entry_bg": "#233759", "entry_fg": "#ffffff", "border": "#457b9d",
        "hover": "#2a4a6b", "gradient_start": "#0d1b2a", "gradient_end": "#1b263b"
    },
    "sunset": {
        "name": "Sunset Glow",
        "bg": "#2d1b69", "fg": "#ffffff", "secondary_bg": "#3c2777",
        "accent": "#ff6b35", "accent_hover": "#e55a31", "danger": "#e63946",
        "danger_hover": "#d00000", "warning": "#ffc300", "info": "#7209b7",
        "success": "#06ffa5", "text_bg": "#4a2c85", "text_fg": "#ffffff",
        "entry_bg": "#5d3493", "entry_fg": "#ffffff", "border": "#7f4fc9",
        "hover": "#6a3ca1", "gradient_start": "#2d1b69", "gradient_end": "#ff6b35"
    },
    "forest": {
        "name": "Forest Green",
        "bg": "#1b2d1b", "fg": "#ffffff", "secondary_bg": "#2d4a2d",
        "accent": "#52b788", "accent_hover": "#40916c", "danger": "#e63946",
        "danger_hover": "#d00000", "warning": "#f77f00", "info": "#52b788",
        "success": "#06ffa5", "text_bg": "#3d5a3d", "text_fg": "#ffffff",
        "entry_bg": "#4a6b4a", "entry_fg": "#ffffff", "border": "#74c69d",
        "hover": "#5a7c5a", "gradient_start": "#1b2d1b", "gradient_end": "#52b788"
    },
    "cyberpunk": {
        "name": "Cyberpunk",
        "bg": "#0a0a0a", "fg": "#00ff9f", "secondary_bg": "#1a1a1a",
        "accent": "#ff0080", "accent_hover": "#e6006b", "danger": "#ff073a",
        "danger_hover": "#e6003a", "warning": "#ffb700", "info": "#00b4ff",
        "success": "#00ff9f", "text_bg": "#2a2a2a", "text_fg": "#00ff9f",
        "entry_bg": "#3a3a3a", "entry_fg": "#00ff9f", "border": "#ff0080",
        "hover": "#4a4a4a", "gradient_start": "#0a0a0a", "gradient_end": "#ff0080"
    },
    "candy": {
        "name": "Candy Pop",
        "bg": "#ffeaa7", "fg": "#2d3436", "secondary_bg": "#ffffff",
        "accent": "#fd79a8", "accent_hover": "#e84393", "danger": "#e17055",
        "danger_hover": "#d63031", "warning": "#fdcb6e", "info": "#74b9ff",
        "success": "#00b894", "text_bg": "#ffffff", "text_fg": "#2d3436",
        "entry_bg": "#ffffff", "entry_fg": "#2d3436", "border": "#fd79a8",
        "hover": "#f8f9fa", "gradient_start": "#ffeaa7", "gradient_end": "#fd79a8"
    }
}

DARK_THEME = {
    "name": "Professional Dark",
    "bg": "#2b2b2b", "fg": "#ffffff", "secondary_bg": "#3c3c3c",
    "accent": "#4CAF50", "accent_hover": "#45a049", "danger": "#f44336",
    "danger_hover": "#da190b", "warning": "#ff9800", "info": "#2196F3",
    "success": "#4CAF50", "text_bg": "#404040", "text_fg": "#ffffff",
    "entry_bg": "#505050", "entry_fg": "#ffffff", "border": "#555555",
    "hover": "#4a4a4a", "gradient_start": "#2b2b2b", "gradient_end": "#3c3c3c"
}

LIGHT_THEME = {
    "name": "Professional Light", 
    "bg": "#f5f5f5", "fg": "#333333", "secondary_bg": "#ffffff",
    "accent": "#4CAF50", "accent_hover": "#45a049", "danger": "#f44336",
    "danger_hover": "#da190b", "warning": "#ff9800", "info": "#2196F3",
    "success": "#4CAF50", "text_bg": "#ffffff", "text_fg": "#333333",
    "entry_bg": "#ffffff", "entry_fg": "#333333", "border": "#cccccc",
    "hover": "#e0e0e0", "gradient_start": "#f5f5f5", "gradient_end": "#ffffff"
}

# --- Enhanced File System Event Handler with Size Checking ---
class SizeAwareDownloadHandler(FileSystemEventHandler):
    """
    Enhanced handler that checks actual file size vs expected size to determine completion.
    Attempts to get expected size from various sources (HTTP HEAD, companion files,
    and a highly experimental/speculative check for Telegram's database).
    """
    def __init__(self, app_instance):
        super().__init__()
        self.app = app_instance
        self.download_queue = []
        self.processing_thread = None
        self.stop_processing_event = threading.Event()
        self.file_creation_times = {} # To track when a file was first detected
        self.file_expected_sizes = {} # Store expected file sizes if found
        self.telegram_db_path = self._find_telegram_db() # Attempt to find Telegram DB

    def _find_telegram_db(self):
        """
        Attempts to locate Telegram's database file (e.g., 'data.db' or similar)
        for potential download info. This is highly experimental and may not work
        reliably across different Telegram versions or OS configurations.
        Telegram's internal database structure is complex and not publicly documented.
        """
        common_telegram_paths = [
            os.path.join(os.path.expanduser("~"), "AppData", "Roaming", "Telegram Desktop", "tdata"), # Windows
            os.path.join(os.path.expanduser("~"), ".local", "share", "TelegramDesktop", "tdata"), # Linux
            os.path.join(os.path.expanduser("~"), "Library", "Application Support", "Telegram Desktop", "tdata"), # macOS
        ]
        
        for base_path in common_telegram_paths:
            if os.path.exists(base_path):
                # Look for database files in subdirectories, often named like 'data0.db', 'data1.db'
                for root, dirs, files in os.walk(base_path):
                    for file in files:
                        # Prioritize files that look like main data stores
                        if file.endswith('.db') and ('data' in file.lower() or 'downloads' in file.lower()):
                            return os.path.join(root, file)
                # If no specific DB file, return the tdata directory itself for broader search later
                return base_path
        return None

    def _get_expected_file_size_from_url(self, url):
        """
        Attempts to get the expected file size from a URL using an HTTP HEAD request.
        This is useful if the download URL is known.
        """
        try:
            response = requests.head(url, timeout=5, allow_redirects=True)
            content_length = response.headers.get('Content-Length')
            if content_length:
                return int(content_length)
        except requests.exceptions.RequestException as e:
            self.app._log_message(f"HTTP HEAD request failed for URL: {e}", "info")
        return None

    def _parse_browser_temp_files(self, file_path):
        """
        Attempts to infer expected size from browser temporary files (e.g., .crdownload).
        This is largely a placeholder as direct parsing of browser temp files for total size
        is complex and browser-specific (e.g., Chrome's .crdownload files don't easily expose total size).
        """
        # For .crdownload, Chrome doesn't typically embed the total size in a parsable way
        # within the .crdownload file itself without deep reverse engineering.
        # The total size is usually known by the browser's internal download manager.
        # This function serves as a hook if such a method were discovered.
        return None

    def _get_telegram_download_info(self, file_path):
        """
        Attempts to extract download information from Telegram's data.
        This is a highly speculative and experimental function. Telegram's internal
        data storage is complex and not officially documented for external parsing.
        It tries to find metadata files or use SQLite if a .db file is found.
        """
        if not self.telegram_db_path or not os.path.exists(self.telegram_db_path):
            return None
            
        filename = os.path.basename(file_path)
        directory = os.path.dirname(file_path)
        
        # Method 1: Look for companion files (e.g., .json, .info) in the same directory
        # Telegram sometimes creates small metadata files alongside downloads.
        for file in os.listdir(directory):
            if file.startswith(filename) and (file.endswith('.json') or file.endswith('.info')):
                metadata_path = os.path.join(directory, file)
                try:
                    with open(metadata_path, 'r', encoding='utf-8', errors='ignore') as f:
                        content = f.read()
                        # Try to parse as JSON
                        try:
                            data = json.loads(content)
                            size_keys = ['size', 'total_size', 'content_length', 'filesize', 'length']
                            for key in size_keys:
                                if key in data and isinstance(data[key], (int, str)):
                                    return int(data[key])
                        except json.JSONDecodeError:
                            # If not JSON, try regex for size patterns in plain text
                            size_patterns = [
                                r'"size":\s*(\d+)',
                                r'"total_size":\s*(\d+)',
                                r'"content_length":\s*(\d+)',
                                r'size=(\d+)',
                            ]
                            for pattern in size_patterns:
                                match = re.search(pattern, content, re.IGNORECASE)
                                if match:
                                    return int(match.group(1))
                except Exception as e:
                    self.app._log_message(f"Error reading Telegram companion file '{metadata_path}': {e}", "info")
        
        # Method 2: Attempt to query a SQLite database if self.telegram_db_path points to one
        # This is highly speculative as table/column names are unknown.
        if self.telegram_db_path.endswith('.db'):
            try:
                conn = sqlite3.connect(self.telegram_db_path)
                cursor = conn.cursor()
                # This query is a guess and will likely fail without specific knowledge of schema
                cursor.execute(f"SELECT size FROM downloads WHERE filename LIKE '%{filename}%' LIMIT 1")
                result = cursor.fetchone()
                if result and result[0]:
                    self.app._log_message(f"Found size in Telegram DB (speculative): {result[0]}", "info")
                    return int(result[0])
            except sqlite3.Error as e:
                self.app._log_message(f"SQLite error accessing Telegram DB: {e}", "info")
            finally:
                if 'conn' in locals() and conn:
                    conn.close()
        
        return None

    def _detect_expected_file_size(self, file_path):
        """
        Tries multiple methods to detect the expected final file size.
        """
        expected_size = None
        
        # Method 1: Check for companion files with size info (most reliable for non-browser downloads)
        expected_size = self._check_companion_files(file_path)
        if expected_size:
            self.app._log_message(f"Expected size from companion file: {expected_size:,} bytes", "info")
            return expected_size
            
        # Method 2: Try to get info from Telegram (if applicable)
        if self._is_likely_telegram_file(file_path):
            expected_size = self._get_telegram_download_info(file_path)
            if expected_size:
                self.app._log_message(f"Expected size from Telegram data (experimental): {expected_size:,} bytes", "info")
                return expected_size
        
        # Method 3: Parse browser temp files (currently a placeholder as it's complex)
        expected_size = self._parse_browser_temp_files(file_path)
        if expected_size:
            self.app._log_message(f"Expected size from browser temp file (experimental): {expected_size:,} bytes", "info")
            return expected_size
        
        # Method 4: If a URL can be inferred (e.g., from clipboard, browser history - not implemented here),
        # perform an HTTP HEAD request. This is beyond the scope of this current implementation.
        
        return None

    def _check_companion_files(self, file_path):
        """
        Looks for companion files (e.g., .json, .info) that might contain size information.
        """
        directory = os.path.dirname(file_path)
        filename_base, _ = os.path.splitext(os.path.basename(file_path))
        
        # Common patterns for companion files
        companion_patterns = [
            f"{os.path.basename(file_path)}.info",
            f"{os.path.basename(file_path)}.meta",
            f"{os.path.basename(file_path)}.json",
            f"{filename_base}.info",
            f"{filename_base}.meta",
            f"{filename_base}.json",
            f".{os.path.basename(file_path)}.info", # Hidden files
            f".{filename_base}.info",
        ]
        
        for pattern in companion_patterns:
            companion_path = os.path.join(directory, pattern)
            if os.path.exists(companion_path):
                try:
                    with open(companion_path, 'r', encoding='utf-8', errors='ignore') as f:
                        content = f.read()
                        # Try to parse as JSON first
                        try:
                            data = json.loads(content)
                            # Look for common size-related keys
                            size_keys = ['size', 'total_size', 'content_length', 'filesize', 'length']
                            for key in size_keys:
                                if key in data and isinstance(data[key], (int, str)):
                                    try:
                                        return int(data[key])
                                    except ValueError:
                                        continue # Skip if not a valid integer
                        except json.JSONDecodeError:
                            # If not JSON, try regex patterns on plain text
                            size_patterns = [
                                r'size[:=\s"]*(\d+)',
                                r'length[:=\s"]*(\d+)',
                                r'bytes[:=\s"]*(\d+)',
                                r'total[:=\s"]*(\d+)',
                            ]
                            for pattern in size_patterns:
                                match = re.search(pattern, content, re.IGNORECASE)
                                if match:
                                    try:
                                        return int(match.group(1))
                                    except ValueError:
                                        continue
                except Exception as e:
                    self.app._log_message(f"Error reading companion file '{companion_path}': {e}", "info")
                    continue
                    
        return None

    def _is_file_temporary(self, file_path):
        """
        Enhanced temporary file detection based on common patterns and extensions.
        """
        file_name = os.path.basename(file_path)
        file_name_lower = file_name.lower()
        
        temp_extensions = (
            ".tmp", ".crdownload", ".part", ".download", ".filepart",
            ".idm", ".idm.tmp", ".idm.bak", ".dwnl", ".inprogress",
            ".downloading", ".temp", ".partial", ".resume",
            ".unconfirmed", ".opdownload", ".!ut", ".td", # .td for Telegram temp
            ".crswap", ".swp", ".lock", ".~"
        )
        
        for ext in temp_extensions:
            if file_name_lower.endswith(ext):
                return True
        
        # Common temporary file patterns in filenames
        if (file_name_lower.startswith("downloading_") or 
            file_name_lower.startswith("temp_") or
            file_name_lower.startswith("~") or
            "_downloading" in file_name_lower or
            file_name.startswith(".")):  # Hidden files often used as temp
            return True
            
        # Check file size - very small files might be incomplete
        try:
            file_size = os.path.getsize(file_path)
            if file_size < 1024:  # Less than 1KB, might be a stub
                return True
        except (OSError, FileNotFoundError):
            return True
            
        return False

    def _is_likely_telegram_file(self, file_path):
        """
        Heuristic to check if a file path is likely related to Telegram downloads.
        Telegram often uses numerical or hash-like filenames without extensions initially.
        """
        path_lower = file_path.lower()
        if "telegram desktop" in path_lower or "tdata" in path_lower:
            return True
            
        file_name = os.path.basename(file_path)
        # Telegram files often have long numerical/hex names without extensions
        if (len(file_name) >= 10 and # Long enough to be a hash/ID
            not "." in file_name and # No extension
            file_name.isalnum()): # Contains only alphanumeric characters
            return True
            
        return False

    def _add_to_queue_if_not_temp(self, file_path):
        """
        Adds a file to the processing queue if it's not a temporary file.
        Attempts to detect expected size and updates GUI.
        """
        if not self._is_file_temporary(file_path):
            # Check minimum file size threshold
            try:
                file_size = os.path.getsize(file_path)
                if file_size < MIN_FILE_SIZE_MB * 1024 * 1024:  # Convert MB to bytes
                    self.app._log_message(f"Skipped small file: {os.path.basename(file_path)} ({file_size:,} bytes)", "info")
                    return
            except (OSError, FileNotFoundError):
                return
                
            self.file_creation_times[file_path] = time.time()
            
            # Try to detect expected file size
            expected_size = self._detect_expected_file_size(file_path)
            if expected_size:
                self.file_expected_sizes[file_path] = expected_size
                self.app.update_status(f"Detected file: {os.path.basename(file_path)} (Expected: {expected_size:,} bytes)")
                self.app._log_message(f"File added with expected size: {os.path.basename(file_path)} -> {expected_size:,} bytes", "info")
            else:
                self.app.update_status(f"Detected file: {os.path.basename(file_path)} (Size unknown)")
                self.app._log_message(f"File added without size info: {os.path.basename(file_path)}", "info")
                
            self.download_queue.append(file_path)
            
            if not self.processing_thread or not self.processing_thread.is_alive():
                self.stop_processing_event.clear()
                self.processing_thread = threading.Thread(target=self._process_downloads)
                self.processing_thread.daemon = True # Allow thread to exit with main app
                self.processing_thread.start()
        else:
            self.app.update_status(f"Skipped temporary file: {os.path.basename(file_path)}")
            self.app._log_message(f"Skipped temporary file: {os.path.basename(file_path)}", "info")

    def on_created(self, event):
        """Called when a file or directory is created."""
        if not event.is_directory:
            self._add_to_queue_if_not_temp(event.src_path)

    def on_moved(self, event):
        """
        Called when a file or directory is moved/renamed.
        This is crucial for detecting completed browser downloads.
        """
        if not event.is_directory:
            # When a file is moved/renamed, the destination path is the final, completed file.
            self._add_to_queue_if_not_temp(event.dest_path)

    def _process_downloads(self):
        """
        Processes files in the download queue to determine if they are complete.
        This runs in a separate thread to avoid blocking the GUI.
        Uses size-aware completion detection.
        """
        while self.download_queue and not self.stop_processing_event.is_set():
            file_path = self.download_queue.pop(0) # Get the first file in queue
            
            if not os.path.exists(file_path):
                self.app._log_message(f"File disappeared before processing: {os.path.basename(file_path)}", "info")
                self._cleanup_file_data(file_path)
                continue
                
            # Check if file has been processing too long
            creation_time = self.file_creation_times.get(file_path, time.time())
            if time.time() - creation_time > MAX_PROCESSING_TIME:
                self.app._log_message(f"Processing timeout for: {os.path.basename(file_path)}", "info")
                self._cleanup_file_data(file_path)
                continue
                
            self.app.update_status(f"Checking download status for: {os.path.basename(file_path)}")
            if self._is_download_complete_size_aware(file_path):
                self.app.notify_download_complete(file_path)
                self._cleanup_file_data(file_path)
            else:
                # If not complete, put it back to re-check later
                self.download_queue.append(file_path)
                time.sleep(2) # Wait a bit before re-checking (longer for size-aware)

    def _is_download_complete_size_aware(self, file_path):
        """
        Enhanced completion check using expected file size when available.
        Falls back to stability-based detection if expected size is unknown.
        """
        if not os.path.exists(file_path):
            return False

        try:
            current_size = os.path.getsize(file_path)
            expected_size = self.file_expected_sizes.get(file_path)
            
            # If we know the expected size, use it for precise detection
            if expected_size:
                # Allow a small tolerance for file system quirks or minor differences
                # (e.g., 0.1% tolerance or a few bytes)
                tolerance = max(1024, expected_size * 0.001) # 1KB or 0.1%
                if abs(current_size - expected_size) <= tolerance:
                    # Double-check that file is stable after reaching expected size
                    # This helps ensure it's not still being written to.
                    time.sleep(1)
                    final_size = os.path.getsize(file_path)
                    if abs(final_size - expected_size) <= tolerance:
                        progress_pct = (current_size / expected_size) * 100 if expected_size > 0 else 100
                        self.app._log_message(f"Size match confirmed: {os.path.basename(file_path)} ({progress_pct:.1f}%)", "info")
                        return True
                else:
                    # Show progress if we know expected size
                    progress_pct = (current_size / expected_size) * 100 if expected_size > 0 else 0
                    self.app.update_status(f"Downloading: {os.path.basename(file_path)} ({progress_pct:.1f}% - {current_size:,}/{expected_size:,} bytes)")
                    return False
            
            # Fall back to stability-based detection if no expected size was found
            return self._is_download_complete_stability(file_path)
            
        except Exception as e:
            self.app._log_message(f"Error in size-aware check for {os.path.basename(file_path)}: {e}", "error")
            return False

    def _is_download_complete_stability(self, file_path, check_interval=2, stable_checks=3):
        """
        Fallback stability-based completion detection.
        Checks if file size and modification time remain stable over several intervals.
        """
        creation_time = self.file_creation_times.get(file_path, time.time())
        time_since_creation = time.time() - creation_time
        
        # For very new files, especially Telegram ones, give them a moment to start
        if self._is_likely_telegram_file(file_path) and time_since_creation < 5:
            return False

        last_size = -1
        last_modified = -1
        
        for i in range(stable_checks):
            try:
                current_size = os.path.getsize(file_path)
                current_modified = os.path.getmtime(file_path)
                
                if (current_size == last_size and 
                    current_modified == last_modified and 
                    current_size > 0): # Ensure it's not a zero-byte file that never grew
                    
                    # Add a small buffer time after stability is detected to be extra sure
                    time_since_modified = time.time() - current_modified
                    if time_since_modified > 2: # File hasn't been modified for at least 2 seconds
                        self.app._log_message(f"Stability check passed for: {os.path.basename(file_path)}", "info")
                        return True
                
                last_size = current_size
                last_modified = current_modified
                time.sleep(check_interval)
                
            except FileNotFoundError:
                # If file disappears during checks, it might have been moved/completed
                # Consider it complete if it existed for at least one check (i.e., i > 0)
                self.app._log_message(f"File disappeared during stability check: {os.path.basename(file_path)}", "info")
                return i > 0
            except Exception as e:
                self.app._log_message(f"Error during stability check for {os.path.basename(file_path)}: {e}", "error")
                return False

        self.app._log_message(f"Stability check failed after {stable_checks} attempts for: {os.path.basename(file_path)}", "info")
        return False

    def _cleanup_file_data(self, file_path):
        """Cleans up tracking data for a file after it's processed."""
        self.file_creation_times.pop(file_path, None)
        self.file_expected_sizes.pop(file_path, None)

    def stop_processing(self):
        """Signals the processing thread to stop and cleans up."""
        self.stop_processing_event.set()
        if self.processing_thread and self.processing_thread.is_alive():
            # Give it a moment to finish current task, then join
            self.processing_thread.join(timeout=5)
        self.file_creation_times.clear()
        self.file_expected_sizes.clear()

# --- Tooltip Class for Better UX ---
class ToolTip:
    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self.tooltip = None
        self.widget.bind("<Enter>", self.show_tooltip)
        self.widget.bind("<Leave>", self.hide_tooltip)
    
    def show_tooltip(self, event=None):
        x, y, _, _ = self.widget.bbox("insert")
        x += self.widget.winfo_rootx() + 25
        y += self.widget.winfo_rooty() + 25
        
        # Create a toplevel window
        self.tooltip = tk.Toplevel(self.widget)
        self.tooltip.wm_overrideredirect(True)
        self.tooltip.wm_geometry(f"+{x}+{y}")
        
        # Create the tooltip label
        label = tk.Label(self.tooltip, text=self.text, 
                        background="#ffffe0", relief="solid", borderwidth=1,
                        font=("Segoe UI", 9), padx=5, pady=2)
        label.pack()
    
    def hide_tooltip(self, event=None):
        if self.tooltip:
            self.tooltip.destroy()
            self.tooltip = None

def create_tooltip(widget, text):
    """Create a tooltip for a given widget"""
    return ToolTip(widget, text)

# --- Main Application Class ---
class DownloadNotifierApp:
    def __init__(self, master):
        self.master = master
        master.title(f"Download Notifier Pro v{APP_VERSION}")
        master.geometry("900x700")
        master.resizable(True, True)
        master.minsize(WINDOW_MIN_WIDTH, WINDOW_MIN_HEIGHT)

        # Application state
        self.monitor_path = tk.StringVar(value=DEFAULT_DOWNLOAD_DIR)
        self.observers = []
        self.event_handler = None
        self.is_monitoring = False
        self.download_history = []
        self.statistics = {
            "total_downloads": 0,
            "total_size": 0,
            "session_start": time.time()
        }
        
        # Settings
        self.default_settings = {
            "sound_enabled": True,
            "popup_enabled": True,
            "min_file_size": MIN_FILE_SIZE_MB,
            "auto_clear_log": False,
            "show_file_details": True,
            "current_theme": "dark",
            "window_width": 950,
            "window_height": 700,
            "always_on_top": False,
            "start_minimized": False,
            "auto_start_monitoring": False,
            "notification_duration": 5,
            "max_recent_downloads": 50,
            "enable_statistics": True,
            "enable_gradient": True,
            "animation_speed": "normal",
            "enable_sound_effects": True,
            "enable_particle_effects": False,
            "enable_notifications_history": True,
            "auto_backup_settings": True,
            "enable_dark_mode_schedule": False,
            "dark_mode_start": "20:00",
            "dark_mode_end": "06:00"
        }
        self.current_theme = self.default_settings["current_theme"]
        self.settings = self.load_settings()
        self.notification_sound_enabled = tk.BooleanVar(value=self.settings.get("sound_enabled", True))
        self.notification_popup_enabled = tk.BooleanVar(value=self.settings.get("popup_enabled", True))
        self.min_file_size = tk.DoubleVar(value=self.settings.get("min_file_size", MIN_FILE_SIZE_MB))
        self.auto_clear_log = tk.BooleanVar(value=self.settings.get("auto_clear_log", False))
        self.show_file_details = tk.BooleanVar(value=self.settings.get("show_file_details", True))
        
        # New creative features
        self.enable_gradient = tk.BooleanVar(value=self.settings.get("enable_gradient", True))
        self.animation_speed = tk.StringVar(value=self.settings.get("animation_speed", "normal"))
        self.enable_sound_effects = tk.BooleanVar(value=self.settings.get("enable_sound_effects", True))
        self.always_on_top = tk.BooleanVar(value=self.settings.get("always_on_top", False))
        
        # Notifications history
        self.notifications_history = []
        
        # Initialize status timer
        self.status_timer = None
        
        # Initialize Pygame mixer
        if not pygame.mixer.get_init():
            try:
                pygame.mixer.init()
            except Exception as e:
                print(f"Could not initialize Pygame mixer in app: {e}")

        # Setup UI
        self.setup_styles()
        self._create_widgets()
        self.apply_theme()
        self._center_window()
        
        # Bind events
        self.master.protocol("WM_DELETE_WINDOW", self.on_closing)
        self.master.bind("<Control-s>", lambda e: self.save_settings())
        self.master.bind("<F5>", lambda e: self.refresh_ui())
        
        # Status bar timer
        self.status_timer = None

    def load_settings(self):
        """Load settings from JSON file"""
        try:
            if os.path.exists(SETTINGS_FILE):
                with open(SETTINGS_FILE, 'r') as f:
                    return json.load(f)
        except Exception as e:
            print(f"Error loading settings: {e}")
        return {}
    
    def save_settings(self):
        """Save current settings to JSON file"""
        try:
            settings = {
                "sound_enabled": self.notification_sound_enabled.get(),
                "popup_enabled": self.notification_popup_enabled.get(),
                "min_file_size": self.min_file_size.get(),
                "auto_clear_log": self.auto_clear_log.get(),
                "show_file_details": self.show_file_details.get(),
                "monitor_paths": self.monitor_path.get(),
                "current_theme": self.current_theme,
                "window_width": self.master.winfo_width(),
                "window_height": self.master.winfo_height(),
                "always_on_top": self.always_on_top.get(),
                "enable_gradient": self.enable_gradient.get(),
                "animation_speed": self.animation_speed.get(),
                "enable_sound_effects": self.enable_sound_effects.get(),
                "use_flat_design": True,  # Modern UI feature
                "enable_tooltips": True,  # Modern UI feature
                "use_card_design": True,  # Modern UI feature
                "card_border_radius": 10, # Modern UI feature
                "button_animation": True  # Modern UI feature
            }
            with open(SETTINGS_FILE, 'w') as f:
                json.dump(settings, f, indent=2)
            self.show_status("Settings saved successfully", "success", 2000)
        except Exception as e:
            self.show_status(f"Error saving settings: {e}", "error", 3000)
    
    def setup_styles(self):
        """Setup ttk styles"""
        self.style = ttk.Style()
        self.style.theme_use('clam')
        
        # Configure styles for different themes
        self.configure_styles()
    
    def configure_styles(self):
        """Configure ttk styles based on current theme"""
        theme = DARK_THEME if self.current_theme == "dark" else LIGHT_THEME
        if self.current_theme in CREATIVE_THEMES:
            theme = CREATIVE_THEMES[self.current_theme]
        
        # Configure ttk styles
        self.style.configure('Title.TLabel', 
                           font=('Segoe UI', 16, 'bold'),
                           background=theme["bg"],
                           foreground=theme["fg"])
        
        self.style.configure('Heading.TLabel',
                           font=('Segoe UI', 12, 'bold'),
                           background=theme["bg"],
                           foreground=theme["fg"])
        
        # Modern flat button design
        self.style.configure('Flat.TButton',
                           font=('Segoe UI', 10),
                           background=theme["accent"],
                           foreground='white',
                           borderwidth=0,
                           focusthickness=0,
                           padding=(12, 8))
        
        # Button when hovered
        self.style.map('Flat.TButton',
                     background=[('active', theme["accent_hover"])],
                     relief=[('pressed', 'flat'), ('!pressed', 'flat')])
        
        # Accent button style
        self.style.configure('FlatAccent.TButton',
                           font=('Segoe UI', 11, 'bold'),
                           background=theme["accent"],
                           foreground='white',
                           borderwidth=0,
                           focusthickness=0,
                           padding=(15, 10))
        
        self.style.map('FlatAccent.TButton',
                     background=[('active', theme["accent_hover"])],
                     relief=[('pressed', 'flat'), ('!pressed', 'flat')])
        
        # Danger button style
        self.style.configure('FlatDanger.TButton',
                           font=('Segoe UI', 11, 'bold'),
                           background=theme["danger"],
                           foreground='white',
                           borderwidth=0,
                           focusthickness=0,
                           padding=(15, 10))
        
        self.style.map('FlatDanger.TButton',
                     background=[('active', theme["danger_hover"])],
                     relief=[('pressed', 'flat'), ('!pressed', 'flat')])
                     
        # Card style for frames
        self.style.configure('Card.TFrame',
                           background=theme["secondary_bg"],
                           relief='raised',
                           borderwidth=0)
                           
        # Keeping legacy styles for backwards compatibility
        self.style.configure('Custom.TButton',
                           font=('Segoe UI', 10),
                           padding=(10, 5))
        
        self.style.configure('Accent.TButton',
                           font=('Segoe UI', 11, 'bold'),
                           padding=(15, 8))
        
        # Notebook styles
        self.style.configure('Custom.TNotebook',
                           background=theme["bg"],
                           borderwidth=0)
        
        self.style.configure('Custom.TNotebook.Tab',
                           padding=(20, 10),
                           font=('Segoe UI', 10))

    def refresh_ui(self):
        """Refresh the UI components"""
        self.apply_theme()
        self.update_statistics_display()
        self.show_status("UI refreshed", "info", 1500)

    def _create_widgets(self):
        """Create the modern UI layout"""
        # Create main container
        self.main_container = tk.Frame(self.master)
        self.main_container.pack(fill="both", expand=True, padx=10, pady=10)
        
        # Create header
        self.create_header()
        
        # Create main content area with notebook
        self.create_main_content()
        
        # Create status bar
        self.create_status_bar()
    
    def create_header(self):
        """Create the application header"""
        header_frame = tk.Frame(self.main_container, height=80)
        header_frame.pack(fill="x", pady=(0, 15))
        header_frame.pack_propagate(False)
        
        # Left side - App title and version
        title_frame = tk.Frame(header_frame)
        title_frame.pack(side="left", fill="y")
        
        self.app_title = tk.Label(title_frame, text="Download Notifier Pro", 
                                 font=("Segoe UI", 20, "bold"))
        self.app_title.pack(anchor="w")
        
        self.version_label = tk.Label(title_frame, text=f"Version {APP_VERSION}",
                                     font=("Segoe UI", 9))
        self.version_label.pack(anchor="w")
        
        # Right side - Enhanced controls with creative themes
        controls_frame = tk.Frame(header_frame)
        controls_frame.pack(side="right", fill="y")
        
        # Creative theme selector
        theme_frame = tk.Frame(controls_frame)
        theme_frame.pack(side="top", anchor="e", pady=(0, 5))
        
        tk.Label(theme_frame, text="🎨", font=("Segoe UI", 12)).pack(side="left")
        
        themes_list = ["dark", "light", "ocean", "sunset", "forest", "cyberpunk", "candy"]
        self.theme_var = tk.StringVar(value=self.current_theme)
        self.theme_dropdown = ttk.Combobox(theme_frame, 
                                         textvariable=self.theme_var,
                                         values=themes_list,
                                         state="readonly",
                                         width=10,
                                         font=("Segoe UI", 9))
        self.theme_dropdown.pack(side="left", padx=5)
        self.theme_dropdown.bind("<<ComboboxSelected>>", self.on_theme_change)
        
        # Quick settings frame
        quick_frame = tk.Frame(controls_frame)
        quick_frame.pack(side="top", anchor="e", pady=(0, 5))
        
        # Always on top toggle
        self.top_btn = tk.Checkbutton(quick_frame,
                                    text="📌 Top",
                                    variable=self.always_on_top,
                                    command=self.toggle_always_on_top,
                                    font=("Segoe UI", 8))
        self.top_btn.pack(side="left", padx=2)
        
        # Gradient toggle
        self.gradient_btn = tk.Checkbutton(quick_frame,
                                         text="🌈 FX",
                                         variable=self.enable_gradient,
                                         command=self.toggle_gradient_effects,
                                         font=("Segoe UI", 8))
        self.gradient_btn.pack(side="left", padx=2)
        
        # Monitoring status indicator
        self.status_indicator = tk.Label(controls_frame, text="● Stopped",
                                        font=("Segoe UI", 10, "bold"))
        self.status_indicator.pack(side="top", anchor="e")
    
    def create_main_content(self):
        """Create the main content area with tabs"""
        # Create notebook for tabs
        self.notebook = ttk.Notebook(self.main_container, style='Custom.TNotebook')
        self.notebook.pack(fill="both", expand=True)
        
        # Tab 1: Monitor Settings
        self.create_monitor_tab()
        
        # Tab 2: Activity Log
        self.create_activity_tab()
        
        # Tab 3: Statistics
        self.create_statistics_tab()
        
        # Tab 5: Creative Dashboard
        self.create_dashboard_tab()
        
        # Tab 6: Notifications History  
        self.create_notifications_tab()
    
    def create_monitor_tab(self):
        """Create the main monitoring tab with modern UI elements"""
        monitor_frame = tk.Frame(self.notebook)
        self.notebook.add(monitor_frame, text="📁 Monitor")
        
        # Directory selection section - Card-based design
        dir_section = ttk.Frame(monitor_frame, style='Card.TFrame')
        dir_section.pack(fill="x", padx=10, pady=10)
        
        # Header for card
        header_frame = tk.Frame(dir_section, bg=self._get_theme_color("secondary_bg"))
        header_frame.pack(fill="x", padx=0, pady=0)
        
        header_label = tk.Label(header_frame, text="📂 Directories to Monitor",
                               font=("Segoe UI", 12, "bold"), 
                               bg=self._get_theme_color("secondary_bg"),
                               fg=self._get_theme_color("fg"))
        header_label.pack(anchor="w", padx=15, pady=(10, 5))
        
        # Divider line
        divider = tk.Frame(dir_section, height=1, bg=self._get_theme_color("border"))
        divider.pack(fill="x", padx=0, pady=(0, 10))
        
        # Path entry with modern styling
        path_frame = tk.Frame(dir_section, bg=self._get_theme_color("secondary_bg"))
        path_frame.pack(fill="x", pady=5, padx=15)
        
        tk.Label(path_frame, text="Paths (comma-separated):",
                font=("Segoe UI", 10),
                bg=self._get_theme_color("secondary_bg"),
                fg=self._get_theme_color("fg")).pack(anchor="w", pady=(0, 5))
        
        entry_frame = tk.Frame(path_frame, bg=self._get_theme_color("secondary_bg"))
        entry_frame.pack(fill="x")
        
        self.path_entry = tk.Entry(entry_frame, textvariable=self.monitor_path,
                                  font=("Segoe UI", 10), 
                                  relief="flat", bd=0,
                                  bg=self._get_theme_color("entry_bg"),
                                  fg=self._get_theme_color("entry_fg"),
                                  insertbackground=self._get_theme_color("fg"))
        self.path_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        create_tooltip(self.path_entry, "Enter one or more directory paths to monitor, separated by commas")
        
        # Modern flat Browse button
        self.browse_button = ttk.Button(entry_frame, text="📁 Browse",
                                      command=self.browse_directory,
                                      style="Flat.TButton")
        self.browse_button.pack(side="right")
        create_tooltip(self.browse_button, "Select a directory to monitor")
        
        # Enhanced Quick path buttons with more creative options
        quick_paths_frame = tk.Frame(dir_section, bg=self._get_theme_color("secondary_bg"))
        quick_paths_frame.pack(fill="x", pady=(10, 15), padx=15)
        
        tk.Label(quick_paths_frame, text="✨ Quick Paths:",
                font=("Segoe UI", 10, "bold"),
                bg=self._get_theme_color("secondary_bg"),
                fg=self._get_theme_color("fg")).pack(anchor="w", pady=(0, 5))
        
        # First row of buttons - flat modern style
        row1_frame = tk.Frame(quick_paths_frame, bg=self._get_theme_color("secondary_bg"))
        row1_frame.pack(fill="x", pady=2)
        
        quick_paths_row1 = [
            ("📥 Downloads", os.path.join(os.path.expanduser("~"), "Downloads"), "Monitor your Downloads folder"),
            ("🖥️ Desktop", os.path.join(os.path.expanduser("~"), "Desktop"), "Monitor your Desktop folder"),
            ("📄 Documents", os.path.join(os.path.expanduser("~"), "Documents"), "Monitor your Documents folder")
        ]
        
        for name, path, tooltip in quick_paths_row1:
            btn = ttk.Button(row1_frame, text=name,
                           command=lambda p=path: self.add_quick_path(p),
                           style="Flat.TButton")
            btn.pack(side="left", padx=3, expand=True, fill="x")
            create_tooltip(btn, tooltip)
        
        # Second row of buttons - flat modern style
        row2_frame = tk.Frame(quick_paths_frame, bg=self._get_theme_color("secondary_bg"))
        row2_frame.pack(fill="x", pady=2)
        
        quick_paths_row2 = [
            ("🎵 Music", os.path.join(os.path.expanduser("~"), "Music"), "Monitor your Music folder"),
            ("🎬 Videos", os.path.join(os.path.expanduser("~"), "Videos"), "Monitor your Videos folder"),
            ("🖼️ Pictures", os.path.join(os.path.expanduser("~"), "Pictures"), "Monitor your Pictures folder")
        ]
        
        for name, path, tooltip in quick_paths_row2:
            btn = ttk.Button(row2_frame, text=name,
                           command=lambda p=path: self.add_quick_path(p),
                           style="Flat.TButton")
            btn.pack(side="left", padx=3, expand=True, fill="x")
            create_tooltip(btn, tooltip)
        
        # Control buttons section - Card-based design
        control_section = ttk.Frame(monitor_frame, style='Card.TFrame')
        control_section.pack(fill="x", padx=10, pady=10)
        
        # Header for control card
        control_header = tk.Frame(control_section, bg=self._get_theme_color("secondary_bg"))
        control_header.pack(fill="x", padx=0, pady=0)
        
        control_label = tk.Label(control_header, text="🎮 Control Panel",
                                font=("Segoe UI", 12, "bold"), 
                                bg=self._get_theme_color("secondary_bg"),
                                fg=self._get_theme_color("fg"))
        control_label.pack(anchor="w", padx=15, pady=(10, 5))
        
        # Divider line
        control_divider = tk.Frame(control_section, height=1, bg=self._get_theme_color("border"))
        control_divider.pack(fill="x", padx=0, pady=(0, 10))
        
        buttons_frame = tk.Frame(control_section, bg=self._get_theme_color("secondary_bg"))
        buttons_frame.pack(fill="x", pady=10, padx=15)
        
        # Start/Stop buttons with flat design
        self.start_button = ttk.Button(buttons_frame, text="▶️ Start Monitoring",
                                     command=self.start_monitoring,
                                     style="FlatAccent.TButton")
        self.start_button.pack(side="left", expand=True, fill="x", padx=(0, 5))
        create_tooltip(self.start_button, "Begin monitoring the selected directories")
        
        self.stop_button = ttk.Button(buttons_frame, text="⏹️ Stop Monitoring",
                                    command=self.stop_monitoring,
                                    style="FlatDanger.TButton",
                                    state="disabled")
        self.stop_button.pack(side="left", expand=True, fill="x", padx=(5, 0))
        create_tooltip(self.stop_button, "Stop monitoring the selected directories")
        
        # Additional controls - flat design
        extra_controls = tk.Frame(control_section, bg=self._get_theme_color("secondary_bg"))
        extra_controls.pack(fill="x", pady=(10, 15), padx=15)
        
        self.stop_alarm_button = ttk.Button(extra_controls, text="🔇 Stop Alarm",
                                          command=self.stop_alarm,
                                          style="FlatDanger.TButton",
                                          state="disabled")
        self.stop_alarm_button.pack(side="left", padx=(0, 10))
        create_tooltip(self.stop_alarm_button, "Stop the currently playing alarm sound")
        
        self.test_sound_button = ttk.Button(extra_controls, text="🔊 Test Sound",
                                          command=self.test_alarm_sound,
                                          style="Flat.TButton")
        self.test_sound_button.pack(side="left", padx=(0, 10))
        create_tooltip(self.test_sound_button, "Play the alarm sound to test your volume settings")
        
        # Status display - Card-based design
        status_section = ttk.Frame(monitor_frame, style='Card.TFrame')
        status_section.pack(fill="both", expand=True, padx=10, pady=10)
        
        # Header for status card
        status_header = tk.Frame(status_section, bg=self._get_theme_color("secondary_bg"))
        status_header.pack(fill="x", padx=0, pady=0)
        
        status_label = tk.Label(status_header, text="📊 Current Status",
                               font=("Segoe UI", 12, "bold"), 
                               bg=self._get_theme_color("secondary_bg"),
                               fg=self._get_theme_color("fg"))
        status_label.pack(anchor="w", padx=15, pady=(10, 5))
        
        # Divider line
        status_divider = tk.Frame(status_section, height=1, bg=self._get_theme_color("border"))
        status_divider.pack(fill="x", padx=0, pady=(0, 10))
        
        self.status_text = tk.Text(status_section, height=6, wrap="word",
                                  font=("Consolas", 9), 
                                  relief="flat", bd=0,
                                  bg=self._get_theme_color("text_bg"),
                                  fg=self._get_theme_color("text_fg"),
                                  insertbackground=self._get_theme_color("text_fg"),
                                  state="disabled")
        self.status_text.pack(fill="both", expand=True, pady=5, padx=15)
    
    def _get_theme_color(self, color_key):
        """Helper method to get theme colors"""
        if self.current_theme == "dark":
            return DARK_THEME.get(color_key, "#333333")
        elif self.current_theme == "light":
            return LIGHT_THEME.get(color_key, "#f5f5f5")
        elif self.current_theme in CREATIVE_THEMES:
            return CREATIVE_THEMES[self.current_theme].get(color_key, "#333333")
        else:
            return DARK_THEME.get(color_key, "#333333")
        
    def create_activity_tab(self):
        """Create the activity log tab"""
        activity_frame = tk.Frame(self.notebook)
        self.notebook.add(activity_frame, text="📜 Activity")
        
        # Log controls
        log_controls = tk.Frame(activity_frame)
        log_controls.pack(fill="x", padx=10, pady=10)
        
        # Filter controls
        filter_frame = tk.LabelFrame(log_controls, text="🔍 Filters", 
                                    font=("Segoe UI", 10, "bold"), padx=10, pady=5)
        filter_frame.pack(side="left", fill="x", expand=True, padx=(0, 10))
        
        self.log_filter = tk.StringVar(value="all")
        filters = [("All", "all"), ("Downloads", "download"), ("Errors", "error"), ("Info", "info")]
        
        for text, value in filters:
            rb = tk.Radiobutton(filter_frame, text=text, variable=self.log_filter,
                               value=value, command=self.filter_log,
                               font=("Segoe UI", 9))
            rb.pack(side="left", padx=5)
        
        # Log action buttons
        actions_frame = tk.Frame(log_controls)
        actions_frame.pack(side="right")
        
        self.clear_log_button = tk.Button(actions_frame, text="🗑️ Clear",
                                         command=self.clear_log,
                                         font=("Segoe UI", 9), relief="raised", bd=1,
                                         padx=10, pady=5)
        self.clear_log_button.pack(side="left", padx=(0, 5))
        
        self.save_log_button = tk.Button(actions_frame, text="💾 Save",
                                        command=self.save_log,
                                        font=("Segoe UI", 9), relief="raised", bd=1,
                                        padx=10, pady=5)
        self.save_log_button.pack(side="left", padx=(0, 5))
        
        self.export_button = tk.Button(actions_frame, text="📤 Export",
                                      command=self.export_log,
                                      font=("Segoe UI", 9), relief="raised", bd=1,
                                      padx=10, pady=5)
        self.export_button.pack(side="left")
        
        # Log display
        log_display_frame = tk.Frame(activity_frame)
        log_display_frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        
        # Create text widget with scrollbars
        self.log_text = tk.Text(log_display_frame, wrap="word", font=("Consolas", 9),
                               relief="solid", bd=1, state="disabled")
        self.log_text.pack(side="left", fill="both", expand=True)
        
        # Configure text tags for different log levels
        self.log_text.tag_config("download", foreground="#4CAF50", font=("Consolas", 9, "bold"))
        self.log_text.tag_config("error", foreground="#f44336", font=("Consolas", 9, "bold"))
        self.log_text.tag_config("warning", foreground="#ff9800", font=("Consolas", 9, "bold"))
        self.log_text.tag_config("info", foreground="#2196F3")
        self.log_text.tag_config("timestamp", foreground="#666666", font=("Consolas", 8))
        
        # Scrollbars
        v_scrollbar = tk.Scrollbar(log_display_frame, orient="vertical", command=self.log_text.yview)
        v_scrollbar.pack(side="right", fill="y")
        self.log_text.config(yscrollcommand=v_scrollbar.set)
        
        h_scrollbar = tk.Scrollbar(activity_frame, orient="horizontal", command=self.log_text.xview)
        h_scrollbar.pack(side="bottom", fill="x", padx=10)
        self.log_text.config(xscrollcommand=h_scrollbar.set)
    
    def create_statistics_tab(self):
        """Create the statistics tab"""
        stats_frame = tk.Frame(self.notebook)
        self.notebook.add(stats_frame, text="📊 Statistics")
        
        # Statistics display
        stats_container = tk.Frame(stats_frame)
        stats_container.pack(fill="both", expand=True, padx=15, pady=15)
        
        # Session statistics
        session_frame = tk.LabelFrame(stats_container, text="📈 Session Statistics",
                                     font=("Segoe UI", 12, "bold"), padx=15, pady=10)
        session_frame.pack(fill="x", pady=(0, 15))
        
        self.create_stat_row(session_frame, "Session Duration:", "session_duration")
        self.create_stat_row(session_frame, "Downloads Detected:", "total_downloads")
        self.create_stat_row(session_frame, "Total Data Size:", "total_size")
        self.create_stat_row(session_frame, "Average File Size:", "avg_size")
        
        # Recent downloads
        recent_frame = tk.LabelFrame(stats_container, text="📥 Recent Downloads",
                                    font=("Segoe UI", 12, "bold"), padx=15, pady=10)
        recent_frame.pack(fill="both", expand=True)
        
        # Create treeview for recent downloads
        columns = ("Time", "Filename", "Size", "Location")
        self.recent_tree = ttk.Treeview(recent_frame, columns=columns, show="headings", height=10)
        
        # Configure columns
        self.recent_tree.heading("Time", text="Time")
        self.recent_tree.heading("Filename", text="Filename")
        self.recent_tree.heading("Size", text="Size")
        self.recent_tree.heading("Location", text="Location")
        
        self.recent_tree.column("Time", width=120, minwidth=100)
        self.recent_tree.column("Filename", width=250, minwidth=200)
        self.recent_tree.column("Size", width=100, minwidth=80)
        self.recent_tree.column("Location", width=300, minwidth=200)
        
        self.recent_tree.pack(fill="both", expand=True, pady=5)
        
        # Treeview scrollbar
        tree_scroll = tk.Scrollbar(recent_frame, orient="vertical", command=self.recent_tree.yview)
        tree_scroll.pack(side="right", fill="y")
        self.recent_tree.config(yscrollcommand=tree_scroll.set)
        
        # Statistics action buttons
        stats_actions = tk.Frame(stats_container)
        stats_actions.pack(fill="x", pady=(10, 0))
        
        tk.Button(stats_actions, text="🔄 Refresh", command=self.update_statistics_display,
                 font=("Segoe UI", 10), relief="raised", bd=1, padx=15, pady=5).pack(side="left")
        
        tk.Button(stats_actions, text="📊 Export Stats", command=self.export_statistics,
                 font=("Segoe UI", 10), relief="raised", bd=1, padx=15, pady=5).pack(side="left", padx=(10, 0))
        
        tk.Button(stats_actions, text="🗑️ Clear History", command=self.clear_statistics,
                 font=("Segoe UI", 10), relief="raised", bd=1, padx=15, pady=5).pack(side="left", padx=(10, 0))
    
    def create_settings_tab(self):
        """Create the settings tab"""
        settings_frame = tk.Frame(self.notebook)
        self.notebook.add(settings_frame, text="⚙️ Settings")
        
        # Create scrollable frame
        canvas = tk.Canvas(settings_frame)
        scrollbar = tk.Scrollbar(settings_frame, orient="vertical", command=canvas.yview)
        scrollable_frame = tk.Frame(canvas)
        
        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        
        # Notification settings
        notif_frame = tk.LabelFrame(scrollable_frame, text="🔔 Notifications",
                                   font=("Segoe UI", 12, "bold"), padx=15, pady=10)
        notif_frame.pack(fill="x", padx=15, pady=(15, 10))
        
        self.sound_checkbox = tk.Checkbutton(notif_frame, text="🔊 Enable sound notifications",
                                            variable=self.notification_sound_enabled,
                                            font=("Segoe UI", 10))
        self.sound_checkbox.pack(anchor="w", pady=2)
        
        self.popup_checkbox = tk.Checkbutton(notif_frame, text="💬 Enable popup notifications",
                                            variable=self.notification_popup_enabled,
                                            font=("Segoe UI", 10))
        self.popup_checkbox.pack(anchor="w", pady=2)
        
        # File filtering settings
        filter_frame = tk.LabelFrame(scrollable_frame, text="🎯 File Filtering",
                                    font=("Segoe UI", 12, "bold"), padx=15, pady=10)
        filter_frame.pack(fill="x", padx=15, pady=10)
        
        size_frame = tk.Frame(filter_frame)
        size_frame.pack(fill="x", pady=5)
        
        tk.Label(size_frame, text="Minimum file size (MB):",
                font=("Segoe UI", 10)).pack(side="left")
        
        self.size_spinbox = tk.Spinbox(size_frame, from_=0.1, to=1000.0, increment=0.5,
                                      textvariable=self.min_file_size, width=10,
                                      font=("Segoe UI", 10))
        self.size_spinbox.pack(side="left", padx=(10, 0))
        
        # Advanced settings
        advanced_frame = tk.LabelFrame(scrollable_frame, text="🔧 Advanced",
                                      font=("Segoe UI", 12, "bold"), padx=15, pady=10)
        advanced_frame.pack(fill="x", padx=15, pady=10)
        
        self.auto_clear_checkbox = tk.Checkbutton(advanced_frame, text="🧹 Auto-clear log (1000+ entries)",
                                                 variable=self.auto_clear_log,
                                                 font=("Segoe UI", 10))
        self.auto_clear_checkbox.pack(anchor="w", pady=2)
        
        self.details_checkbox = tk.Checkbutton(advanced_frame, text="📝 Show detailed file information",
                                              variable=self.show_file_details,
                                              font=("Segoe UI", 10))
        self.details_checkbox.pack(anchor="w", pady=2)
        
        # Application settings
        app_frame = tk.LabelFrame(scrollable_frame, text="🎨 Application",
                                 font=("Segoe UI", 12, "bold"), padx=15, pady=10)
        app_frame.pack(fill="x", padx=15, pady=10)
        
        # Theme selection
        theme_selection = tk.Frame(app_frame)
        theme_selection.pack(fill="x", pady=5)
        
        tk.Label(theme_selection, text="Theme:", font=("Segoe UI", 10)).pack(side="left")
        
        self.theme_var = tk.StringVar(value=self.current_theme)
        for theme in ["light", "dark"]:
            rb = tk.Radiobutton(theme_selection, text=theme.title(), variable=self.theme_var,
                               value=theme, command=self.apply_theme,
                               font=("Segoe UI", 10))
            rb.pack(side="left", padx=(10, 0))
        
        # Action buttons
        actions_frame = tk.Frame(scrollable_frame)
        actions_frame.pack(fill="x", padx=15, pady=15)
        
        tk.Button(actions_frame, text="💾 Save Settings", command=self.save_settings,
                 font=("Segoe UI", 11, "bold"), relief="raised", bd=2,
                 padx=20, pady=8).pack(side="left")
        
        tk.Button(actions_frame, text="🔄 Reset to Defaults", command=self.reset_settings,
                 font=("Segoe UI", 10), relief="raised", bd=1,
                 padx=15, pady=8).pack(side="left", padx=(10, 0))
        
        tk.Button(actions_frame, text="ℹ️ About", command=self.show_about,
                 font=("Segoe UI", 10), relief="raised", bd=1,
                 padx=15, pady=8).pack(side="right")
        
    def create_status_bar(self):
        """Create the status bar"""
        self.status_bar = tk.Frame(self.main_container, height=30, relief="sunken", bd=1)
        self.status_bar.pack(fill="x", side="bottom", pady=(10, 0))
        self.status_bar.pack_propagate(False)
        
        # Status text
        self.status_label = tk.Label(self.status_bar, text="Ready to monitor downloads...",
                                    font=("Segoe UI", 9), anchor="w")
        self.status_label.pack(side="left", fill="x", expand=True, padx=10)
        
        # Progress indicator (hidden by default)
        self.progress_var = tk.DoubleVar()
        self.progress_bar = ttk.Progressbar(self.status_bar, variable=self.progress_var,
                                          mode="determinate", length=150)
        # Don't pack initially
        
        # Connection status
        self.connection_label = tk.Label(self.status_bar, text="●", 
                                        font=("Segoe UI", 12), fg="red")
        self.connection_label.pack(side="right", padx=(0, 10))
    
    def create_stat_row(self, parent, label, key):
        """Create a statistics display row"""
        frame = tk.Frame(parent)
        frame.pack(fill="x", pady=2)
        
        tk.Label(frame, text=label, font=("Segoe UI", 10)).pack(side="left")
        
        value_label = tk.Label(frame, text="--", font=("Segoe UI", 10, "bold"))
        value_label.pack(side="right")
        
        # Store reference for updating
        setattr(self, f"stat_{key}", value_label)
    
    def _center_window(self):
        """Center the window on screen"""
        self.master.update_idletasks()
        width = self.master.winfo_width()
        height = self.master.winfo_height()
        x = (self.master.winfo_screenwidth() // 2) - (width // 2)
        y = (self.master.winfo_screenheight() // 2) - (height // 2)
        self.master.geometry(f'{width}x{height}+{x}+{y}')
    
    def toggle_theme(self):
        """Toggle between light and dark themes"""
        self.current_theme = "dark" if self.current_theme == "light" else "light"
        self.theme_var.set(self.current_theme)
        self.apply_theme()
    
    def apply_theme(self):
        """Apply the current theme to all widgets using enhanced theme system"""
        # Use enhanced theme system
        self.apply_enhanced_theme()
        self.configure_styles()

    def configure_styles(self):
        """Configure ttk styles for current theme"""
        if self.current_theme in CREATIVE_THEMES:
            theme = CREATIVE_THEMES[self.current_theme]
        elif self.current_theme == "dark":
            theme = DARK_THEME
        else:
            theme = LIGHT_THEME
            
        style = ttk.Style()
        style.theme_use('clam')
        
        # Configure notebook style
        style.configure('Custom.TNotebook', 
                       background=theme["bg"],
                       tabmargins=[2, 5, 2, 0])
        style.configure('Custom.TNotebook.Tab',
                       background=theme["secondary_bg"],
                       foreground=theme["fg"],
                       padding=[12, 8])
        style.map('Custom.TNotebook.Tab',
                 background=[('selected', theme["accent"]),
                           ('active', theme["hover"])])
    
    def style_button(self, button, theme):
        """Apply theme-specific styling to buttons"""
        try:
            button_text = button.cget("text")
            
            if "Start" in button_text or "▶️" in button_text:
                button.config(bg=theme["accent"], fg="white",
                             activebackground=theme["accent_hover"])
            elif "Stop" in button_text or "⏹️" in button_text:
                button.config(bg=theme["danger"], fg="white",
                             activebackground=theme["danger_hover"])
            else:
                button.config(bg=theme["secondary_bg"], fg=theme["fg"],
                             activebackground=theme["hover"])
        except:
            pass
    
    def show_status(self, message, level="info", duration=0):
        """Show status message with optional auto-clear"""
        colors = {
            "info": "#2196F3",
            "success": "#4CAF50", 
            "warning": "#ff9800",
            "error": "#f44336"
        }
        
        self.status_label.config(text=message, fg=colors.get(level, "#333333"))
        
        if duration > 0:
            if self.status_timer:
                self.master.after_cancel(self.status_timer)
            self.status_timer = self.master.after(duration, 
                lambda: self.status_label.config(text="Ready to monitor downloads...", 
                                                fg="#333333"))
    
    def add_quick_path(self, path):
        """Add a quick path to monitoring directories"""
        current = self.monitor_path.get()
        if current and current.strip():
            if path not in current:
                self.monitor_path.set(f"{current}, {path}")
        else:
            self.monitor_path.set(path)
        
        self.show_status(f"Added: {os.path.basename(path)}", "success", 2000)
    
    def browse_directory(self):
        """Enhanced directory browser"""
        selected_dir = filedialog.askdirectory(
            initialdir=self.monitor_path.get().split(',')[0].strip() if self.monitor_path.get() else os.path.expanduser("~"),
            title="Select Directory to Monitor"
        )
        if selected_dir:
            self.add_quick_path(selected_dir)
    
    def test_alarm_sound(self):
        """Test the alarm sound"""
        if os.path.exists(ALARM_SOUND_FILE):
            threading.Thread(target=self._play_test_sound, daemon=True).start()
        else:
            self.show_status("Alarm sound file not found!", "error", 3000)
    
    def _play_test_sound(self):
        """Play test sound in background thread"""
        try:
            pygame.mixer.music.load(ALARM_SOUND_FILE)
            pygame.mixer.music.play()
            self.show_status("Playing test sound...", "info", 2000)
        except Exception as e:
            self.show_status(f"Sound test failed: {e}", "error", 3000)

    def log_message(self, message, level="info"):
        """Enhanced logging with filtering and formatting"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        formatted_message = f"[{timestamp}] {message}\n"
        
        # Apply to main log
        self.status_text.config(state="normal")
        self.status_text.insert(tk.END, formatted_message, level)
        self.status_text.see(tk.END)
        self.status_text.config(state="disabled")
        
        # Apply to activity tab log
        self.log_text.config(state="normal")
        
        # Insert timestamp
        self.log_text.insert(tk.END, f"[{timestamp}] ", "timestamp")
        
        # Insert message with appropriate tag
        level_icons = {
            "download": "📥 ",
            "error": "❌ ",
            "warning": "⚠️ ",
            "info": "ℹ️ "
        }
        icon = level_icons.get(level, "")
        self.log_text.insert(tk.END, f"{icon}{message}\n", level)
        
        self.log_text.see(tk.END)
        self.log_text.config(state="disabled")
        
        # Auto-clear if enabled and log is too long
        if self.auto_clear_log.get():
            line_count = int(self.log_text.index('end-1c').split('.')[0])
            if line_count > 1000:
                self.clear_log(auto=True)
    
    def filter_log(self):
        """Filter log display based on selection"""
        filter_value = self.log_filter.get()
        # This would require storing log entries separately and rebuilding
        # For now, just show a status message
        self.show_status(f"Showing {filter_value} entries", "info", 2000)
    
    def clear_log(self, auto=False):
        """Clear the activity log"""
        self.log_text.config(state="normal")
        self.log_text.delete(1.0, tk.END)
        self.log_text.config(state="disabled")
        
        self.status_text.config(state="normal")
        self.status_text.delete(1.0, tk.END)
        self.status_text.config(state="disabled")
        
        if not auto:
            self.log_message("Log cleared manually", "info")
        else:
            self.log_message("Log auto-cleared (1000+ entries)", "info")
    
    def save_log(self):
        """Save log to file"""
        try:
            filename = filedialog.asksaveasfilename(
                defaultextension=".txt",
                filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
                title="Save Activity Log",
                initialname=f"download_log_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
            )
            if filename:
                with open(filename, 'w', encoding='utf-8') as f:
                    log_content = self.log_text.get(1.0, tk.END)
                    f.write(f"Download Notifier Pro v{APP_VERSION} - Activity Log\n")
                    f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                    f.write("=" * 50 + "\n\n")
                    f.write(log_content)
                
                self.show_status(f"Log saved: {os.path.basename(filename)}", "success", 3000)
        except Exception as e:
            self.show_status(f"Save failed: {e}", "error", 3000)
    
    def export_log(self):
        """Export log in multiple formats"""
        try:
            filename = filedialog.asksaveasfilename(
                defaultextension=".json",
                filetypes=[
                    ("JSON files", "*.json"),
                    ("CSV files", "*.csv"),
                    ("Text files", "*.txt")
                ],
                title="Export Activity Log",
                initialname=f"download_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            )
            
            if filename:
                ext = os.path.splitext(filename)[1].lower()
                
                if ext == ".json":
                    self.export_log_json(filename)
                elif ext == ".csv":
                    self.export_log_csv(filename)
                else:
                    self.save_log()  # Fallback to text
                    
        except Exception as e:
            self.show_status(f"Export failed: {e}", "error", 3000)
    
    def export_log_json(self, filename):
        """Export log as JSON"""
        log_data = {
            "metadata": {
                "version": APP_VERSION,
                "exported": datetime.now().isoformat(),
                "session_start": datetime.fromtimestamp(self.statistics["session_start"]).isoformat()
            },
            "statistics": self.statistics,
            "downloads": self.download_history
        }
        
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(log_data, f, indent=2, ensure_ascii=False)
        
        self.show_status(f"Exported JSON: {os.path.basename(filename)}", "success", 3000)
    
    def export_log_csv(self, filename):
        """Export log as CSV"""
        import csv
        
        with open(filename, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(["Timestamp", "Filename", "Size", "Path", "Status"])
            
            for download in self.download_history:
                writer.writerow([
                    download.get("timestamp", ""),
                    download.get("filename", ""),
                    download.get("size", ""),
                    download.get("path", ""),
                    download.get("status", "")
                ])
        
        self.show_status(f"Exported CSV: {os.path.basename(filename)}", "success", 3000)
    
    def update_statistics_display(self):
        """Update the statistics display"""
        # Calculate session duration
        duration = time.time() - self.statistics["session_start"]
        hours, remainder = divmod(duration, 3600)
        minutes, seconds = divmod(remainder, 60)
        duration_str = f"{int(hours):02d}:{int(minutes):02d}:{int(seconds):02d}"
        
        # Update statistics labels
        self.stat_session_duration.config(text=duration_str)
        self.stat_total_downloads.config(text=str(self.statistics["total_downloads"]))
        
        # Format total size
        total_bytes = self.statistics["total_size"]
        if total_bytes >= 1024**3:
            size_str = f"{total_bytes / (1024**3):.2f} GB"
        elif total_bytes >= 1024**2:
            size_str = f"{total_bytes / (1024**2):.2f} MB"
        elif total_bytes >= 1024:
            size_str = f"{total_bytes / 1024:.2f} KB"
        else:
            size_str = f"{total_bytes} bytes"
        
        self.stat_total_size.config(text=size_str)
        
        # Calculate average size
        if self.statistics["total_downloads"] > 0:
            avg_bytes = self.statistics["total_size"] / self.statistics["total_downloads"]
            if avg_bytes >= 1024**2:
                avg_str = f"{avg_bytes / (1024**2):.2f} MB"
            elif avg_bytes >= 1024:
                avg_str = f"{avg_bytes / 1024:.2f} KB"
            else:
                avg_str = f"{avg_bytes:.0f} bytes"
        else:
            avg_str = "N/A"
        
        self.stat_avg_size.config(text=avg_str)
        
        # Update recent downloads tree
        self.update_recent_downloads()
    
    def update_recent_downloads(self):
        """Update the recent downloads tree view"""
        # Clear existing items
        for item in self.recent_tree.get_children():
            self.recent_tree.delete(item)
        
        # Add recent downloads (last 50)
        recent_downloads = self.download_history[-50:] if len(self.download_history) > 50 else self.download_history
        
        for download in reversed(recent_downloads):  # Most recent first
            self.recent_tree.insert("", "end", values=(
                download.get("timestamp", ""),
                download.get("filename", ""),
                download.get("size_formatted", ""),
                download.get("directory", "")
            ))
    
    def export_statistics(self):
        """Export statistics to file"""
        try:
            filename = filedialog.asksaveasfilename(
                defaultextension=".json",
                filetypes=[("JSON files", "*.json"), ("Text files", "*.txt")],
                title="Export Statistics",
                initialname=f"download_stats_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            )
            
            if filename:
                stats_data = {
                    "export_time": datetime.now().isoformat(),
                    "session_statistics": self.statistics,
                    "download_history": self.download_history,
                    "settings": {
                        "min_file_size": self.min_file_size.get(),
                        "monitored_paths": self.monitor_path.get().split(',')
                    }
                }
                
                with open(filename, 'w', encoding='utf-8') as f:
                    json.dump(stats_data, f, indent=2, ensure_ascii=False)
                
                self.show_status(f"Statistics exported: {os.path.basename(filename)}", "success", 3000)
                
        except Exception as e:
            self.show_status(f"Export failed: {e}", "error", 3000)
    
    def clear_statistics(self):
        """Clear statistics and download history"""
        if messagebox.askyesno("Clear Statistics", 
                              "Are you sure you want to clear all statistics and download history?"):
            self.statistics = {
                "total_downloads": 0,
                "total_size": 0,
                "session_start": time.time()
            }
            self.download_history.clear()
            self.update_statistics_display()
            self.show_status("Statistics cleared", "info", 2000)
    
    def reset_settings(self):
        """Reset all settings to defaults"""
        if messagebox.askyesno("Reset Settings", 
                              "Are you sure you want to reset all settings to defaults?"):
            self.notification_sound_enabled.set(True)
            self.notification_popup_enabled.set(True)
            self.min_file_size.set(MIN_FILE_SIZE_MB)
            self.auto_clear_log.set(False)
            self.show_file_details.set(True)
            self.current_theme = "light"
            self.theme_var.set("light")
            self.apply_theme()
    def start_monitoring(self):
        """Enhanced monitoring with better UI feedback"""
        paths_to_monitor_str = self.monitor_path.get()
        paths = [p.strip() for p in paths_to_monitor_str.split(',') if p.strip()]

        if not paths:
            messagebox.showerror("Error", "No directories specified for monitoring.")
            return

        if self.is_monitoring:
            self.show_status("Already monitoring", "warning", 2000)
            return

        # Update global MIN_FILE_SIZE_MB from settings
        global MIN_FILE_SIZE_MB
        MIN_FILE_SIZE_MB = self.min_file_size.get()

        # Create enhanced handler
        self.event_handler = SizeAwareDownloadHandler(self)
        self.observers = []
        monitoring_successful_paths = []

        for path_to_monitor in paths:
            if not os.path.isdir(path_to_monitor):
                self.log_message(f"Invalid directory: {path_to_monitor}", "error")
                continue
                
            try:
                observer = Observer()
                observer.schedule(self.event_handler, path_to_monitor, recursive=True)
                observer.start()
                self.observers.append(observer)
                monitoring_successful_paths.append(path_to_monitor)
                self.log_message(f"Started monitoring: {path_to_monitor}", "info")
            except Exception as e:
                self.log_message(f"Failed to monitor {path_to_monitor}: {e}", "error")

        if monitoring_successful_paths:
            self.is_monitoring = True
            self.start_button.config(state="disabled")
            self.stop_button.config(state="normal")
            
            # Update status indicator
            self.status_indicator.config(text="● Running", fg="#4CAF50")
            self.connection_label.config(fg="#4CAF50")
            
            paths_str = ", ".join([os.path.basename(p) for p in monitoring_successful_paths])
            self.show_status(f"Monitoring {len(monitoring_successful_paths)} director{'y' if len(monitoring_successful_paths) == 1 else 'ies'}: {paths_str}", "success")
            
            self.log_message(f"Enhanced monitoring started for {len(monitoring_successful_paths)} directories", "info")
        else:
            messagebox.showerror("Error", "No valid directories found to start monitoring.")
            self.show_status("Monitoring failed: No valid directories", "error", 3000)

    def stop_monitoring(self):
        """Enhanced stop monitoring with better feedback"""
        if not self.is_monitoring:
            self.show_status("Not currently monitoring", "warning", 2000)
            return

        self.show_status("Stopping monitoring...", "info")
        
        for observer in self.observers:
            observer.stop()
        for observer in self.observers:
            observer.join()
        self.observers = []

        if self.event_handler:
            self.event_handler.stop_processing()
            self.event_handler = None

        self.is_monitoring = False
        self.start_button.config(state="normal")
        self.stop_button.config(state="disabled")
        
        # Update status indicator
        self.status_indicator.config(text="● Stopped", fg="#f44336")
        self.connection_label.config(fg="#f44336")
        
        self.show_status("Monitoring stopped", "info", 2000)
        self.log_message("Monitoring stopped by user", "info")

    def update_status(self, message):
        """Legacy compatibility method"""
        self.show_status(message, "info")

    def _log_message(self, message, tag=None):
        """Legacy compatibility method"""
        level_map = {"download": "download", "error": "error", "info": "info"}
        self.log_message(message, level_map.get(tag, "info"))

    def notify_download_complete(self, file_path):
        """Enhanced download completion notification"""
        download_name = os.path.basename(file_path)
        
        try:
            file_size = os.path.getsize(file_path)
            
            # Format size
            if file_size >= 1024**3:
                size_str = f"{file_size / (1024**3):.2f} GB"
            elif file_size >= 1024**2:
                size_str = f"{file_size / (1024**2):.2f} MB"
            elif file_size >= 1024:
                size_str = f"{file_size / 1024:.2f} KB"
            else:
                size_str = f"{file_size:,} bytes"
                
            # Update statistics
            self.statistics["total_downloads"] += 1
            self.statistics["total_size"] += file_size
            
            # Add to download history
            download_record = {
                "timestamp": datetime.now().strftime("%H:%M:%S"),
                "filename": download_name,
                "size": file_size,
                "size_formatted": size_str,
                "path": file_path,
                "directory": os.path.dirname(file_path),
                "status": "completed"
            }
            self.download_history.append(download_record)
            
            # Create notification message
            if self.show_file_details.get():
                notification_msg = f"📥 Download Complete!\n\nFile: {download_name}\nSize: {size_str}\nLocation: {os.path.dirname(file_path)}"
            else:
                notification_msg = f"📥 Download Complete!\n\n{download_name}\nSize: {size_str}"
            
            # Log the completion
            self.log_message(f"Download completed: {download_name} ({size_str})", "download")
            
            # Show notifications
            self.master.after(0, lambda: self._show_notification_and_play_sound(download_name, notification_msg))
            
            # Update statistics display if on statistics tab
            self.master.after(100, self.update_statistics_display)
            
        except Exception as e:
            self.log_message(f"Error processing completed download {download_name}: {e}", "error")
            # Fallback notification
            self.master.after(0, lambda: self._show_notification_and_play_sound(download_name))

    def _show_notification_and_play_sound(self, download_name, notification_msg=None):
        """Enhanced notification display"""
        if not notification_msg:
            notification_msg = f"📥 File '{download_name}' has finished downloading!"
            
        self.show_status(f"✅ Download Complete: {download_name}", "success", 5000)

        # Play sound if enabled
        if self.notification_sound_enabled.get():
            sound_thread = threading.Thread(target=self._play_alarm_sound, daemon=True)
            sound_thread.start()

        # Show popup if enabled
        if self.notification_popup_enabled.get():
            # Create custom notification dialog
            self.show_custom_notification(download_name, notification_msg)

    def show_custom_notification(self, title, message):
        """Show a custom styled notification dialog"""
        dialog = tk.Toplevel(self.master)
        dialog.title("Download Complete")
        dialog.geometry("400x200")
        dialog.resizable(False, False)
        dialog.transient(self.master)
        dialog.grab_set()
        
        # Center the dialog
        dialog.update_idletasks()
        x = (dialog.winfo_screenwidth() // 2) - (400 // 2)
        y = (dialog.winfo_screenheight() // 2) - (200 // 2)
        dialog.geometry(f"400x200+{x}+{y}")
        
        # Apply theme
        theme = DARK_THEME if self.current_theme == "dark" else LIGHT_THEME
        dialog.config(bg=theme["bg"])
        
        # Content frame
        content = tk.Frame(dialog, bg=theme["bg"], padx=20, pady=20)
        content.pack(fill="both", expand=True)
        
        # Icon and title
        header = tk.Frame(content, bg=theme["bg"])
        header.pack(fill="x", pady=(0, 15))
        
        icon_label = tk.Label(header, text="📥", font=("Segoe UI", 24), bg=theme["bg"], fg=theme["fg"])
        icon_label.pack(side="left")
        
        title_label = tk.Label(header, text="Download Complete!", 
                              font=("Segoe UI", 14, "bold"), bg=theme["bg"], fg=theme["accent"])
        title_label.pack(side="left", padx=(10, 0))
        
        # Message
        msg_label = tk.Label(content, text=message, font=("Segoe UI", 10), 
                            bg=theme["bg"], fg=theme["fg"], justify="left", wraplength=350)
        msg_label.pack(fill="x", pady=(0, 15))
        
        # Buttons
        button_frame = tk.Frame(content, bg=theme["bg"])
        button_frame.pack(fill="x")
        
        ok_button = tk.Button(button_frame, text="OK", command=dialog.destroy,
                             font=("Segoe UI", 10, "bold"), bg=theme["accent"], fg="white",
                             relief="flat", padx=20, pady=8)
        ok_button.pack(side="right")
        
        # Auto-close after 10 seconds
        dialog.after(10000, dialog.destroy)

    def show_about(self):
        """Enhanced about dialog"""
        dialog = tk.Toplevel(self.master)
        dialog.title("About Download Notifier Pro")
        dialog.geometry("500x400")
        dialog.resizable(False, False)
        dialog.transient(self.master)
        dialog.grab_set()
        
        # Center dialog
        dialog.update_idletasks()
        x = (dialog.winfo_screenwidth() // 2) - (500 // 2)
        y = (dialog.winfo_screenheight() // 2) - (400 // 2)
        dialog.geometry(f"500x400+{x}+{y}")
        
        # Apply theme
        theme = DARK_THEME if self.current_theme == "dark" else LIGHT_THEME
        dialog.config(bg=theme["bg"])
        
        # Content
        content = tk.Frame(dialog, bg=theme["bg"], padx=30, pady=30)
        content.pack(fill="both", expand=True)
        
        # App icon and title
        title_frame = tk.Frame(content, bg=theme["bg"])
        title_frame.pack(fill="x", pady=(0, 20))
        
        icon = tk.Label(title_frame, text="📥", font=("Segoe UI", 32), bg=theme["bg"])
        icon.pack()
        
        title = tk.Label(title_frame, text="Download Notifier Pro", 
                        font=("Segoe UI", 18, "bold"), bg=theme["bg"], fg=theme["accent"])
        title.pack()
        
        version = tk.Label(title_frame, text=f"Version {APP_VERSION}", 
                          font=("Segoe UI", 12), bg=theme["bg"], fg=theme["fg"])
        version.pack()
        
        # Description
        desc_text = """
An intelligent download monitoring application that watches specified 
directories and notifies you when downloads are complete.

Features:
• Smart download detection with size-aware algorithms
• Multiple directory monitoring with recursive support
• Customizable notifications (sound + popup)
• Real-time activity logging and statistics
• Modern dark/light theme support
• Export capabilities for logs and statistics
• Enhanced temporary file filtering
• Processing timeout protection

Created by: Sandaru Gunathilake
Enhanced by: AI Assistant

This software is open source and free to use.
        """
        
        desc = tk.Label(content, text=desc_text.strip(), font=("Segoe UI", 10),
                       bg=theme["bg"], fg=theme["fg"], justify="left")
        desc.pack(fill="x", pady=20)
        
        # Buttons
        button_frame = tk.Frame(content, bg=theme["bg"])
        button_frame.pack(fill="x", pady=(20, 0))
        
        github_button = tk.Button(button_frame, text="🌐 GitHub", 
                                 command=lambda: webbrowser.open("https://github.com/RensithUdara/Download-Notifer-App"),
                                 font=("Segoe UI", 10), bg=theme["info"], fg="white",
                                 relief="flat", padx=15, pady=6)
        github_button.pack(side="left")
        
        close_button = tk.Button(button_frame, text="Close", command=dialog.destroy,
                                font=("Segoe UI", 10, "bold"), bg=theme["secondary_bg"], fg=theme["fg"],
                                relief="flat", padx=20, pady=6)
        close_button.pack(side="right")

    def stop_alarm(self):
        """Enhanced alarm stopping"""
        if pygame.mixer.music.get_busy():
            pygame.mixer.music.stop()
            self.stop_alarm_button.config(state="disabled")
            self.show_status("Alarm stopped", "info", 2000)
            self.log_message("Alarm manually stopped", "info")
        else:
            self.show_status("No alarm is currently playing", "warning", 2000)

    def _play_alarm_sound(self):
        """Enhanced alarm sound playback"""
        if not self.notification_sound_enabled.get():
            return
            
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init()

            if os.path.exists(ALARM_SOUND_FILE):
                pygame.mixer.music.load(ALARM_SOUND_FILE)
                pygame.mixer.music.play()
                
                # Enable stop button
                self.master.after(0, lambda: self.stop_alarm_button.config(state="normal"))
                
                # Wait for sound to finish
                while pygame.mixer.music.get_busy():
                    time.sleep(0.1)
                    
                # Disable stop button
                self.master.after(0, lambda: self.stop_alarm_button.config(state="disabled"))
            else:
                self.log_message(f"Alarm sound file not found: {ALARM_SOUND_FILE}", "error")
                
        except pygame.error as e:
            self.log_message(f"Audio playback error: {e}", "error")
        except Exception as e:
            self.log_message(f"Unexpected sound error: {e}", "error")

    def on_closing(self):
        """Enhanced graceful shutdown"""
        if self.is_monitoring:
            if messagebox.askyesno("Exit", "Monitoring is active. Stop monitoring and exit?"):
                self.stop_monitoring()
            else:
                return
        
        # Save settings before closing
        self.save_settings()
        
        # Stop any playing sounds
        if pygame.mixer.music.get_busy():
            pygame.mixer.music.stop()
        if pygame.mixer.get_init():
            pygame.mixer.quit()
            
        self.master.destroy()

    def _apply_theme(self, theme_colors):
        """Applies the specified theme colors to the widgets."""
        # The root window (self.master) only supports 'bg' for background
        self.master.config(bg=theme_colors["bg"])

        for widget in self.themable_widgets:
            # Skip the root window as it's handled above
            if widget == self.master:
                continue

            if isinstance(widget, tk.Text):
                widget.config(bg=theme_colors["text_bg"], fg=theme_colors["text_fg"])
                # Update tag colors for log text
                widget.tag_config("download", foreground="blue")
                widget.tag_config("error", foreground="red")
                widget.tag_config("info", foreground="grey")
            elif isinstance(widget, tk.Entry):
                widget.config(bg=theme_colors["entry_bg"], fg=theme_colors["entry_fg"], insertbackground=theme_colors["fg"])
            elif isinstance(widget, tk.Button):
                # Specific button colors from theme
                if widget == self.start_button:
                    widget.config(bg=theme_colors["button_bg"], fg=theme_colors["button_fg"])
                elif widget == self.stop_button:
                    widget.config(bg=theme_colors["stop_button_bg"], fg=theme_colors["stop_button_fg"])
                elif widget == self.browse_button:
                    widget.config(bg=theme_colors["browse_button_bg"], fg=theme_colors["browse_button_fg"])
                elif widget == self.stop_alarm_button:
                    widget.config(bg=theme_colors["stop_alarm_button_bg"], fg=theme_colors["stop_alarm_button_fg"])
                elif widget in [self.clear_log_button, self.save_log_button]:
                    widget.config(bg=theme_colors["browse_button_bg"], fg=theme_colors["browse_button_fg"])
            elif isinstance(widget, tk.Label):
                # Apply foreground based on label type
                if widget == self.about_link_label:
                    widget.config(bg=theme_colors["bg"], fg=theme_colors["about_link_fg"])
                    widget.config(font=self.footer_font) # Reset font to default (not underlined)
                else: # General labels (including app_title_label and path_frame labels)
                    widget.config(bg=theme_colors["bg"], fg=theme_colors["fg"])
            elif isinstance(widget, (tk.Frame, tk.LabelFrame)):
                widget.config(bg=theme_colors["bg"])
            elif isinstance(widget, (tk.Checkbutton, tk.Spinbox)):
                widget.config(bg=theme_colors["bg"], fg=theme_colors["fg"])

    def _browse_directory(self):
        """Opens a directory selection dialog."""
        selected_dir = filedialog.askdirectory(initialdir=self.monitor_path.get())
        if selected_dir:
            # If there are already paths, add the new one with comma separation
            current_paths = self.monitor_path.get()
            if current_paths and current_paths.strip():
                self.monitor_path.set(f"{current_paths}, {selected_dir}")
            else:
                self.monitor_path.set(selected_dir)

    def _clear_log(self):
        """Clears the activity log."""
        self.log_text.config(state="normal")
        self.log_text.delete(1.0, tk.END)
        self.log_text.config(state="disabled")
        self._log_message("Log cleared", "info")

    def _save_log(self):
        """Saves the activity log to a file."""
        try:
            filename = filedialog.asksaveasfilename(
                defaultextension=".txt",
                filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
                title="Save Activity Log"
            )
            if filename:
                with open(filename, 'w', encoding='utf-8') as f:
                    log_content = self.log_text.get(1.0, tk.END)
                    f.write(log_content)
                self._log_message(f"Log saved to: {filename}", "info")
                messagebox.showinfo("Success", f"Log saved successfully to:\n{filename}")
        except Exception as e:
            self._log_message(f"Error saving log: {e}", "error")
            messagebox.showerror("Error", f"Failed to save log:\n{e}")

    def start_monitoring(self):
        """Starts monitoring the selected directory using SizeAwareDownloadHandler."""
        paths_to_monitor_str = self.monitor_path.get()
        # Split by comma and clean up whitespace, filter out empty strings
        paths = [p.strip() for p in paths_to_monitor_str.split(',') if p.strip()]

        if not paths:
            messagebox.showerror("Error", "No directories specified for monitoring.")
            return

        if self.is_monitoring:
            self.update_status("Already monitoring.")
            return

        # Update global MIN_FILE_SIZE_MB from settings
        global MIN_FILE_SIZE_MB
        MIN_FILE_SIZE_MB = self.min_file_size.get()

        # Use the new size-aware handler
        self.event_handler = SizeAwareDownloadHandler(self)
        self.observers = [] # Reset list of observers
        monitoring_successful_paths = []

        for path_to_monitor in paths:
            if not os.path.isdir(path_to_monitor):
                self._log_message(f"Warning: Invalid directory path skipped: {path_to_monitor}", "error")
                continue
            try:
                # Changed recursive to True to monitor subdirectories
                observer = Observer()
                observer.schedule(self.event_handler, path_to_monitor, recursive=True)
                observer.start()
                self.observers.append(observer)
                monitoring_successful_paths.append(path_to_monitor)
            except Exception as e:
                self._log_message(f"Failed to start monitoring for {path_to_monitor}: {e}", "error")

        if monitoring_successful_paths:
            self.is_monitoring = True
            self.start_button.config(state="disabled")
            self.stop_button.config(state="normal")
            self.update_status(f"Size-aware monitoring started for: {', '.join([os.path.basename(p) for p in monitoring_successful_paths])}")
            self._log_message(f"Size-aware monitoring started for: {', '.join(monitoring_successful_paths)}", "info")
        else:
            messagebox.showerror("Error", "No valid directories found to start monitoring.")
            self.update_status("Monitoring failed: No valid directories.")

    def stop_monitoring(self):
        """Stops monitoring the directory."""
        if not self.is_monitoring:
            self.update_status("Not currently monitoring.")
            return

        for observer in self.observers:
            observer.stop()
        for observer in self.observers:
            observer.join() # Wait for all observer threads to terminate
        self.observers = [] # Clear the list of observers

        if self.event_handler:
            self.event_handler.stop_processing() # Stop the download processing thread
            self.event_handler = None

        self.is_monitoring = False
        self.start_button.config(state="normal")
        self.stop_button.config(state="disabled")
        self.update_status("Monitoring stopped.")
        self._log_message("Monitoring stopped.", "info")

    def stop_alarm(self):
        """Stops the currently playing alarm sound."""
        if pygame.mixer.music.get_busy():
            pygame.mixer.music.stop()
            self.stop_alarm_button.config(state="disabled")
            self.update_status("Alarm stopped.")
            self._log_message("Alarm manually stopped.", "info")
        else:
            self.update_status("No alarm is currently playing.")

    def update_status(self, message):
        """Updates the status label in the GUI."""
        self.master.after(0, lambda: self.status_label.config(text=message))

    def _log_message(self, message, tag=None):
        """Adds a message to the log text area."""
        self.master.after(0, lambda: self._insert_log_message(message, tag))

    def _insert_log_message(self, message, tag):
        self.log_text.config(state="normal")
        self.log_text.insert(tk.END, f"{time.strftime('%H:%M:%S')} - {message}\n", tag)
        self.log_text.see(tk.END) # Scroll to the end
        self.log_text.config(state="disabled")

    def notify_download_complete(self, file_path):
        """
        Triggers the notification (sound and GUI update) when a download is complete.
        This method is called from the DownloadHandler thread, so it uses master.after()
        to safely update the GUI. Includes file size in notification.
        """
        download_name = os.path.basename(file_path)
        try:
            file_size = os.path.getsize(file_path)
            size_mb = file_size / (1024 * 1024)
            
            if size_mb >= 1: # Use MB for files 1MB or larger
                size_str = f"{size_mb:.2f} MB"
            elif file_size >= 1024: # Use KB for files 1KB or larger
                size_kb = file_size / 1024
                size_str = f"{size_kb:.2f} KB"
            else: # Use bytes for smaller files
                size_str = f"{file_size:,} bytes"
                
            status_msg = f"Download Complete: {download_name} ({size_str})"
            notification_msg = f"File '{download_name}' has finished downloading!\n\nSize: {size_str}"
            
        except Exception as e:
            status_msg = f"Download Complete: {download_name}"
            notification_msg = f"File '{download_name}' has finished downloading! (Size unknown)"
            self._log_message(f"Could not get file size for notification: {e}", "error")
            
        self.master.after(0, lambda: self._show_notification_and_play_sound(download_name, notification_msg))
        self._log_message(status_msg, "download")

    def _play_alarm_sound(self):
        """Plays the alarm sound using pygame.mixer.music."""
        if not self.notification_sound_enabled.get():
            return
            
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init() # Ensure mixer is initialized in this thread if it wasn't already

            pygame.mixer.music.load(ALARM_SOUND_FILE)
            pygame.mixer.music.play()
            self.master.after(0, lambda: self.stop_alarm_button.config(state="normal")) # Enable stop button
            # Wait for sound to finish, then disable stop button
            while pygame.mixer.music.get_busy():
                time.sleep(0.1)
            self.master.after(0, lambda: self.stop_alarm_button.config(state="disabled")) # Disable stop button
        except pygame.error as e:
            self._log_message(f"Error playing sound with Pygame in thread: {e}. Check if '{ALARM_SOUND_FILE}' exists and is a valid audio file.", "error")
        except Exception as e:
            self._log_message(f"An unexpected error occurred in sound thread: {e}", "error")

    def _show_notification_and_play_sound(self, download_name, notification_msg=None):
        """Helper to show notification and play sound on the main thread."""
        if not notification_msg:
            notification_msg = f"File '{download_name}' has finished downloading!"
            
        self.update_status(f"Download Complete: {download_name}!")

        # Start a new thread to play the alarm sound
        if self.notification_sound_enabled.get():
            sound_thread = threading.Thread(target=self._play_alarm_sound)
            sound_thread.daemon = True # Allow thread to exit with main app
            sound_thread.start()

        # Show the message box on the main thread (this will block until dismissed)
        if self.notification_popup_enabled.get():
            messagebox.showinfo("Download Complete", notification_msg)

    def _show_about(self):
        """Displays an about message box."""
        messagebox.showinfo(
            "About Download Notifier",
            "Version: 1.1.0 (Enhanced)\n"
            "Created by: Sandaru Gunathilake\n"
            "Enhanced by: AI Assistant\n\n"
            "This application monitors specified directories for completed downloads\n"
            "and notifies you with customizable alarms and pop-ups. Features include:\n\n"
            "• Size-aware download detection\n"
            "• Multiple directory monitoring\n"
            "• Configurable file size filtering\n"
            "• Activity logging with save/clear options\n"
            "• Customizable notifications\n"
            "• Enhanced temporary file detection\n"
            "• Processing timeout protection"
        )

    def _on_about_link_enter(self, event):
        """Changes about link appearance on mouse enter (light theme only)."""
        self.about_link_label.config(fg=LIGHT_THEME["about_link_fg"], font=(self.footer_font[0], self.footer_font[1], "underline"))

    def _on_about_link_leave(self, event):
        """Resets about link appearance on mouse leave (light theme only)."""
        self.about_link_label.config(fg=LIGHT_THEME["about_link_fg"], font=self.footer_font)

    def on_closing(self):
        """Handles graceful shutdown when the window is closed."""
        if self.is_monitoring:
            self.stop_monitoring()
        # Ensure any playing music is stopped before quitting mixer
        if pygame.mixer.music.get_busy():
            pygame.mixer.music.stop()
        if pygame.mixer.get_init():
            pygame.mixer.quit()
        # If pygame was initialized, it's good practice to quit all modules
        # However, pygame.mixer.quit() is often sufficient for most use cases
        # and pygame.quit() can sometimes cause issues if other modules were
        # not explicitly initialized. Let's stick to the mixer for now as that's all we use.
        # pygame.quit()
        self.master.destroy()

    # --- Creative Enhancement Methods ---
    
    def create_dashboard_tab(self):
        """Create an advanced dashboard with visual analytics"""
        dashboard_frame = tk.Frame(self.notebook)
        self.notebook.add(dashboard_frame, text="📊 Dashboard")
        
        # Create scrollable canvas for dashboard
        canvas = tk.Canvas(dashboard_frame)
        scrollbar = ttk.Scrollbar(dashboard_frame, orient="vertical", command=canvas.yview)
        scrollable_dashboard = tk.Frame(canvas)
        
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        canvas.create_window((0, 0), window=scrollable_dashboard, anchor="nw")
        
        # Real-time monitoring section
        monitoring_frame = tk.LabelFrame(scrollable_dashboard, text="🔴 Live Monitoring",
                                       font=("Segoe UI", 12, "bold"), padx=15, pady=10)
        monitoring_frame.pack(fill="x", padx=15, pady=10)
        
        # Current activity indicator
        self.activity_canvas = tk.Canvas(monitoring_frame, height=100)
        self.activity_canvas.pack(fill="x", pady=10)
        
        # System performance metrics
        performance_frame = tk.LabelFrame(scrollable_dashboard, text="⚡ Performance",
                                        font=("Segoe UI", 12, "bold"), padx=15, pady=10)
        performance_frame.pack(fill="x", padx=15, pady=10)
        
        metrics_grid = tk.Frame(performance_frame)
        metrics_grid.pack(fill="x", pady=5)
        
        # CPU and Memory usage (simulated)
        self.create_metric_widget(metrics_grid, "CPU", "💻", 0, 0)
        self.create_metric_widget(metrics_grid, "Memory", "🧠", 0, 1)
        self.create_metric_widget(metrics_grid, "Disk I/O", "💾", 1, 0)
        self.create_metric_widget(metrics_grid, "Network", "🌐", 1, 1)
        
        # Update scrollregion
        scrollable_dashboard.update_idletasks()
        canvas.configure(scrollregion=canvas.bbox("all"))

    def create_metric_widget(self, parent, name, icon, row, col):
        """Create a metric display widget"""
        metric_frame = tk.Frame(parent, relief="raised", bd=2)
        metric_frame.grid(row=row, column=col, padx=10, pady=5, sticky="ew")
        parent.grid_columnconfigure(col, weight=1)
        
        tk.Label(metric_frame, text=f"{icon} {name}", 
                font=("Segoe UI", 10, "bold")).pack()
        
        # Progress bar for metric
        progress = ttk.Progressbar(metric_frame, length=100, mode="determinate")
        progress.pack(pady=5)
        
        # Value label
        value_label = tk.Label(metric_frame, text="0%", font=("Segoe UI", 9))
        value_label.pack()
        
        # Store reference for updates
        setattr(self, f"metric_{name.lower().replace(' ', '_')}", (progress, value_label))

    def create_notifications_tab(self):
        """Create notifications history tab"""
        notifications_frame = tk.Frame(self.notebook)
        self.notebook.add(notifications_frame, text="🔔 Notifications")
        
        # Header with controls
        header_frame = tk.Frame(notifications_frame)
        header_frame.pack(fill="x", padx=15, pady=10)
        
        tk.Label(header_frame, text="📜 Notifications History", 
                font=("Segoe UI", 14, "bold")).pack(side="left")
        
        # Clear history button
        tk.Button(header_frame, text="🗑️ Clear", 
                 command=self.clear_notifications_history,
                 font=("Segoe UI", 9)).pack(side="right")
        
        # Notifications listbox with enhanced styling
        list_frame = tk.Frame(notifications_frame)
        list_frame.pack(fill="both", expand=True, padx=15, pady=(0, 15))
        
        # Listbox with scrollbar
        scrollbar_notif = tk.Scrollbar(list_frame)
        scrollbar_notif.pack(side="right", fill="y")
        
        self.notifications_listbox = tk.Listbox(list_frame, 
                                              yscrollcommand=scrollbar_notif.set,
                                              font=("Consolas", 10),
                                              height=20)
        self.notifications_listbox.pack(side="left", fill="both", expand=True)
        scrollbar_notif.config(command=self.notifications_listbox.yview)
        
        # Sample notifications for demo
        self.add_sample_notifications()

    def add_sample_notifications(self):
        """Add sample notifications for demo"""
        sample_notifications = [
            "🎉 Welcome to Download Notifier Pro!",
            "📁 Monitoring started for Downloads folder",
            "⚙️ Settings saved successfully",
            "🎨 Theme changed to Ocean Breeze"
        ]
        
        for notification in sample_notifications:
            timestamp = time.strftime("%H:%M:%S")
            self.notifications_listbox.insert(0, f"[{timestamp}] {notification}")

    def on_theme_change(self, event=None):
        """Handle theme change from dropdown"""
        new_theme = self.theme_var.get()
        self.current_theme = new_theme
        self.apply_enhanced_theme()
        self.save_settings()

    def apply_enhanced_theme(self):
        """Apply enhanced themes including creative ones with modern UI elements"""
        if self.current_theme in CREATIVE_THEMES:
            theme = CREATIVE_THEMES[self.current_theme]
        elif self.current_theme == "dark":
            theme = DARK_THEME
        else:
            theme = LIGHT_THEME
        
        # Apply theme to main window
        self.master.configure(bg=theme["bg"])
        
        # Update ttk styles for flat design and card-based UI
        self.configure_styles()
        
        # Apply to all frames and widgets recursively
        self.apply_theme_to_widget(self.master, theme)
        
        # Update status indicator
        if hasattr(self, 'status_indicator'):
            if self.is_monitoring:
                self.status_indicator.configure(fg=theme["success"])
            else:
                self.status_indicator.configure(fg=theme["danger"])
        
        # Apply gradient effects if enabled
        if self.enable_gradient.get() and "gradient_start" in theme:
            self.apply_gradient_effects(theme)
            
        # Apply shadow effects to card frames if using card design
        settings = self.load_settings()
        if settings.get("use_card_design", True):
            self.apply_card_shadows()

    def apply_theme_to_widget(self, widget, theme):
        """Recursively apply theme to widget and children"""
        try:
            widget_class = widget.winfo_class()
            
            if widget_class in ['Frame', 'Toplevel', 'TFrame']:
                # For ttk frames, we need to check if it's a card frame
                if widget_class == 'TFrame' and hasattr(widget, 'cget') and widget.cget('style') == 'Card.TFrame':
                    # This is a card frame, handle it differently
                    pass
                else:
                    widget.configure(bg=theme["bg"])
            elif widget_class == 'Label':
                widget.configure(bg=theme["bg"], fg=theme["fg"])
            elif widget_class == 'Button':
                # Apply modern flat design for buttons
                settings = self.load_settings()
                if settings.get("use_flat_design", True):
                    widget.configure(bg=theme["accent"], fg="white",
                                   activebackground=theme["accent_hover"],
                                   relief="flat", bd=0, highlightthickness=0)
                else:
                    widget.configure(bg=theme["accent"], fg=theme["bg"],
                                   activebackground=theme["accent_hover"])
            elif widget_class == 'Entry':
                widget.configure(bg=theme["entry_bg"], fg=theme["entry_fg"],
                               insertbackground=theme["fg"],
                               relief="flat", bd=1)
            elif widget_class == 'Text':
                widget.configure(bg=theme["text_bg"], fg=theme["text_fg"],
                               insertbackground=theme["fg"])
            elif widget_class == 'Listbox':
                widget.configure(bg=theme["text_bg"], fg=theme["text_fg"],
                               selectbackground=theme["accent"])
        except:
            pass  # Skip widgets that don't support these options
        
        # Apply to children
        for child in widget.winfo_children():
            self.apply_theme_to_widget(child, theme)
            
    def apply_card_shadows(self):
        """Apply shadow effects to card frames for modern look"""
        try:
            # Find all card frames and apply shadow effects
            for widget in self.master.winfo_children():
                self._find_and_apply_card_shadows(widget)
        except Exception as e:
            # Silently handle exceptions
            pass
    
    def _find_and_apply_card_shadows(self, widget):
        """Recursively find Card.TFrame widgets and apply shadows"""
        try:
            if widget.winfo_class() == 'TFrame':
                # Check if this is a card frame (using style attribute)
                if hasattr(widget, 'cget') and widget.cget('style') == 'Card.TFrame':
                    # Add subtle shadow effect with border radius
                    widget.configure(relief='raised', borderwidth=1)
            
            # Process children
            for child in widget.winfo_children():
                self._find_and_apply_card_shadows(child)
        except:
            pass

    def apply_gradient_effects(self, theme):
        """Apply gradient background effects"""
        if hasattr(self, 'activity_canvas'):
            # Create gradient effect on activity canvas
            self.activity_canvas.delete("gradient")
            
            width = self.activity_canvas.winfo_width()
            height = self.activity_canvas.winfo_height()
            
            if width > 1 and height > 1:
                # Create gradient rectangles
                for i in range(height):
                    ratio = i / height
                    # Simple gradient from start to end color
                    color = self.interpolate_color(theme["gradient_start"], 
                                                 theme["gradient_end"], ratio)
                    self.activity_canvas.create_rectangle(0, i, width, i+1, 
                                                        outline=color, fill=color,
                                                        tags="gradient")

    def interpolate_color(self, color1, color2, ratio):
        """Interpolate between two hex colors"""
        try:
            # Convert hex to RGB
            r1, g1, b1 = int(color1[1:3], 16), int(color1[3:5], 16), int(color1[5:7], 16)
            r2, g2, b2 = int(color2[1:3], 16), int(color2[3:5], 16), int(color2[5:7], 16)
            
            # Interpolate
            r = int(r1 + (r2 - r1) * ratio)
            g = int(g1 + (g2 - g1) * ratio)
            b = int(b1 + (b2 - b1) * ratio)
            
            return f"#{r:02x}{g:02x}{b:02x}"
        except:
            return color1

    def toggle_always_on_top(self):
        """Toggle always on top functionality"""
        self.master.attributes('-topmost', self.always_on_top.get())
        self.save_settings()

    def toggle_gradient_effects(self):
        """Toggle gradient effects"""
        if self.enable_gradient.get():
            self.apply_enhanced_theme()
        else:
            # Disable gradients by applying normal theme
            self.apply_enhanced_theme()
        self.save_settings()

    def minimize_to_tray(self):
        """Minimize to system tray (placeholder)"""
        self.master.iconify()
        self.update_status("Minimized to taskbar")

    def toggle_fullscreen(self):
        """Toggle fullscreen mode"""
        current_state = self.master.attributes('-fullscreen')
        self.master.attributes('-fullscreen', not current_state)

    def clear_notifications_history(self):
        """Clear notifications history"""
        if hasattr(self, 'notifications_listbox'):
            self.notifications_listbox.delete(0, tk.END)
        self.notifications_history.clear()

    def start_background_animations(self):
        """Start background animations if enabled"""
        if self.enable_gradient.get():
            self.animate_activity_indicator()

    def animate_activity_indicator(self):
        """Animate the activity indicator"""
        if hasattr(self, 'activity_canvas') and self.enable_gradient.get():
            # Simple pulsing animation
            current_time = time.time()
            pulse = (math.sin(current_time * 2) + 1) * 0.5  # 0 to 1
            
            # Update canvas with pulse effect
            try:
                if self.is_monitoring:
                    self.activity_canvas.delete("pulse")
                    width = self.activity_canvas.winfo_width()
                    height = self.activity_canvas.winfo_height()
                    
                    if width > 1 and height > 1:
                        # Create pulsing circle
                        center_x, center_y = width // 2, height // 2
                        radius = int(20 + pulse * 10)
                        
                        self.activity_canvas.create_oval(
                            center_x - radius, center_y - radius,
                            center_x + radius, center_y + radius,
                            fill=f"#{int(255 * pulse):02x}ff{int(255 * (1-pulse)):02x}",
                            tags="pulse"
                        )
            except:
                pass
            
            # Schedule next animation frame
            self.master.after(100, self.animate_activity_indicator)

    def setup_keyboard_shortcuts(self):
        """Setup enhanced keyboard shortcuts"""
        self.master.bind('<Control-s>', lambda e: self.save_settings())
        self.master.bind('<F5>', lambda e: self.refresh_statistics())
        self.master.bind('<Escape>', lambda e: self.master.iconify())
        self.master.bind('<F11>', lambda e: self.toggle_fullscreen())
        self.master.bind('<Control-t>', lambda e: self.cycle_themes())
        self.master.bind('<Control-g>', lambda e: self.toggle_gradient_effects())

    def cycle_themes(self):
        """Cycle through available themes"""
        themes_list = ["dark", "light"] + list(CREATIVE_THEMES.keys())
        current_index = themes_list.index(self.current_theme)
        next_index = (current_index + 1) % len(themes_list)
        
        self.theme_var.set(themes_list[next_index])
        self.on_theme_change()

    def show_enhanced_notification(self, title, message, notification_type="info"):
        """Show enhanced notification with animation"""
        if self.notification_popup_enabled.get():
            # Create notification window
            notif_window = tk.Toplevel(self.master)
            notif_window.title(title)
            notif_window.geometry("350x150")
            notif_window.resizable(False, False)
            
            # Center on screen
            x = (notif_window.winfo_screenwidth() // 2) - 175
            y = 50
            notif_window.geometry(f"350x150+{x}+{y}")
            
            # Make it always on top
            notif_window.attributes('-topmost', True)
            
            # Get current theme
            if self.current_theme in CREATIVE_THEMES:
                theme = CREATIVE_THEMES[self.current_theme]
            elif self.current_theme == "dark":
                theme = DARK_THEME
            else:
                theme = LIGHT_THEME
            
            # Style notification
            notif_window.configure(bg=theme["bg"])
            
            # Icon and title
            header_frame = tk.Frame(notif_window, bg=theme["bg"])
            header_frame.pack(fill="x", padx=10, pady=10)
            
            icons = {"info": "ℹ️", "success": "✅", "warning": "⚠️", "error": "❌"}
            icon = icons.get(notification_type, "ℹ️")
            
            tk.Label(header_frame, text=f"{icon} {title}", 
                    font=("Segoe UI", 12, "bold"),
                    bg=theme["bg"], fg=theme["fg"]).pack()
            
            # Message
            tk.Label(notif_window, text=message, 
                    font=("Segoe UI", 10),
                    bg=theme["bg"], fg=theme["fg"],
                    wraplength=300, justify="center").pack(pady=10)
            
            # Close button
            tk.Button(notif_window, text="Close", 
                     command=notif_window.destroy,
                     bg=theme["accent"], fg=theme["bg"],
                     font=("Segoe UI", 9)).pack(pady=5)
            
            # Auto-close after 5 seconds
            notif_window.after(5000, notif_window.destroy)
            
            # Add to history
            timestamp = time.strftime("%H:%M:%S")
            self.notifications_history.append(f"[{timestamp}] {title}: {message}")
            
            if hasattr(self, 'notifications_listbox'):
                self.notifications_listbox.insert(0, f"[{timestamp}] {title}: {message}")

    def load_settings(self):
        """Load enhanced settings"""
        try:
            with open(SETTINGS_FILE, 'r') as f:
                saved_settings = json.load(f)
            
            # Merge with defaults
            settings = self.default_settings.copy()
            settings.update(saved_settings)
            return settings
        except:
            return self.default_settings.copy()

    def save_settings(self):
        """Save enhanced settings"""
        try:
            settings = {
                "sound_enabled": self.notification_sound_enabled.get(),
                "popup_enabled": self.notification_popup_enabled.get(),
                "min_file_size": self.min_file_size.get(),
                "auto_clear_log": self.auto_clear_log.get(),
                "show_file_details": self.show_file_details.get(),
                "current_theme": self.current_theme,
                "window_width": self.master.winfo_width(),
                "window_height": self.master.winfo_height(),
                "always_on_top": self.always_on_top.get(),
                "enable_gradient": self.enable_gradient.get(),
                "animation_speed": self.animation_speed.get(),
                "enable_sound_effects": self.enable_sound_effects.get()
            }
            
            with open(SETTINGS_FILE, 'w') as f:
                json.dump(settings, f, indent=2)
            
            self.update_status("Settings saved successfully! ✅")
            
        except Exception as e:
            self.update_status(f"Error saving settings: {e}")

    def update_enhanced_status(self, message, status_type="info"):
        """Update status with enhanced styling"""
        if hasattr(self, 'status_label'):
            self.status_label.configure(text=message)
        
        # Show temporary notification
        self.show_enhanced_notification("Status Update", message, status_type)

# --- Main Execution ---
if __name__ == "__main__":
    # Initialize Pygame mixer
    try:
        pygame.init()
        pygame.mixer.init()
    except Exception as e:
        print(f"Could not initialize Pygame mixer: {e}")
        print("Sound notifications will not be available.")

    # Create alarm sound file if it doesn't exist
    if not os.path.exists(ALARM_SOUND_FILE):
        try:
            # Generate a simple beep sound
            import wave
            import struct
            import math
            
            def generate_beep(frequency=800, duration=1.0, sample_rate=44100, amplitude=0.5):
                frames = int(duration * sample_rate)
                sound_data = []
                
                for i in range(frames):
                    sample = amplitude * math.sin(2 * math.pi * frequency * i / sample_rate)
                    sound_data.append(int(sample * 32767))
                
                return sound_data
            
            beep_data = generate_beep(frequency=800, duration=1.5)
            
            with wave.open(ALARM_SOUND_FILE, 'w') as wav_file:
                wav_file.setnchannels(1)  # Mono
                wav_file.setsampwidth(2)  # 2 bytes per sample
                wav_file.setframerate(44100)
                
                for sample in beep_data:
                    wav_file.writeframes(struct.pack('<h', sample))
            
            print(f"Generated {ALARM_SOUND_FILE} successfully!")
            
        except Exception as e:
            print(f"Could not create alarm sound file: {e}")
            print("You may need to provide your own alarm.wav file.")

    # Create and run the application
    root = tk.Tk()
    
    # Set application icon if available
    try:
        if sys.platform.startswith('win'):
            root.wm_iconbitmap(default='alarm.ico')  # You can add an icon file
    except:
        pass  # Icon not available
    
    app = DownloadNotifierApp(root)
    
    try:
        root.mainloop()
    except KeyboardInterrupt:
        print("\nApplication interrupted by user")
        app.on_closing()
    except Exception as e:
        print(f"Application error: {e}")
        app.on_closing()
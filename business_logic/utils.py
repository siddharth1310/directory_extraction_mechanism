# In-built packages (Standard Library modules)
import re
import os
from glob import glob
from pathlib import Path
from typing import Iterable, Optional
from datetime import datetime, timezone

# External packages


# Our Own Imports
from business_logic.schemas import DuplicatePolicy, FileType

def iter_regular_files(root_dir : Path) -> Iterable[Path]:
    for dirpath, dirnames, filenames in os.walk(root_dir, topdown = True, followlinks = False):
        for name in filenames:
            path = Path(dirpath)/name
            
            if path.is_file():
                yield path


def collect_all_files(directory : Path) -> list[Path]:
    return list(iter_regular_files(directory))


def get_allowed_extensions(file_types : Optional[set[FileType]]) -> set[str]:
    if not file_types:
        return set()
    
    return {"." + ft.value.lower() for ft in file_types}


def collect_files_by_extensions(directory : Path, extensions : set[str]) -> list[Path]:
    if not extensions:
        raise ValueError("mode = by_types requires non-empty 'file_types'")
    
    return [p for p in iter_regular_files(root_dir = directory) if p.suffix.lower() in extensions]


def is_path_within(base_dir : Path, target_path : Path) -> bool:
    try:
        resolved_base = base_dir.resolve()
        resolved_target = target_path.resolve()
        
        resolved_target.relative_to(resolved_base)
        return True
    except Exception:
        return False


def collect_files_by_names(base_dir : Path, 
                           requested_names : Optional[list[str]], 
                           case_insensitive : bool = False, 
                           duplicate_policy : DuplicatePolicy = DuplicatePolicy.all) -> tuple[list[Path], list[str]]:
    if not requested_names:
        raise ValueError("mode = by_names requires non-empty 'file_names'")
    
    base = base_dir.resolve()
    found_files : list[Path] = []
    missing_names : list[str] = []
    
    needs_bare_lookup = any("\\" not in n and "/" not in n for n in requested_names if n)
    
    filename_index = None
    if needs_bare_lookup:
        filename_index = {}
        for p in iter_regular_files(base):
            key = p.name.lower() if case_insensitive else p.name
            filename_index.setdefault(key, []).append(p.resolve())

    for original in requested_names:
        if original is None:
            continue
        name = original.strip()
        if not name:
            continue
    
        has_sep = ("/" in name) or ("\\" in name)
        if has_sep:
            rel_path = Path(name.replace("\\", "/"))
            candidate = (base/rel_path).resolve()
            if candidate.is_file() and is_path_within(base, candidate):
                found_files.append(candidate)
            else:
                missing_names.append(original)
        else:
            if not filename_index:
                missing_names.append(original)
                continue
            key = name.lower() if case_insensitive else name
            matches = filename_index.get(key, [])
            
            if not matches:
                missing_names.append(original)
                continue
            
            if len(matches) == 1 or duplicate_policy == DuplicatePolicy.all:
                found_files.extend(matches)
            elif duplicate_policy == DuplicatePolicy.first:
                found_files.append(matches[0])
            else:
                missing_names.append(original + " (ambiguous; multiple matches)")
    
    unique_sorted = sorted({p.resolve() for p in found_files})
    return unique_sorted, missing_names


def get_file_size_bytes(file_path : Path) -> int:
    return file_path.stat().st_size

def get_modified_time_utc(file_path : Path) -> datetime:
    return datetime.fromtimestamp(file_path.stat().st_mtime, tz = timezone.utc)

def convert_to_utc(dt : Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo = timezone.utc)
    
    return dt.astimezone(timezone.utc)

def apply_guardrails(base_dir : Path, 
                     files : list[Path], 
                     max_file_size_mb : Optional[float], 
                     modified_after : Optional[datetime], 
                     modified_before : Optional[datetime], 
                     limit : Optional[int] = None) -> tuple[list[Path], dict[str, int]]:
    max_bytes = int(max_file_size_mb * 1024 * 1024) if max_file_size_mb else None
    
    after_utc = convert_to_utc(modified_after)
    before_utc = convert_to_utc(modified_before)
    
    if after_utc and before_utc and after_utc >= before_utc:
        raise ValueError("'modified_after' must be earlier than 'modified_before'")
    kept_files : list[Path] = []
    skip_summary = {"too_large" : 0, "outside_time_window" : 0, "disappeared" : 0, "files" : []}
    for path in files:
        try:
            if max_bytes and get_file_size_bytes(path) > max_bytes:
                skip_summary["too_large"] = skip_summary["too_large"] + 1
                skip_summary["files"].append(path)
                continue
            
            mtime = get_modified_time_utc(path)
            passes_time = True
            
            if after_utc and not (mtime > after_utc):
                passes_time = False
            
            if before_utc and not(mtime < before_utc):
                passes_time = False
            
            if not passes_time:
                skip_summary["outside_time_window"] = skip_summary["outside_time_window"] + 1
                skip_summary["outside_time_window"].append(path)
                continue
            
            kept_files.append(path)
            
        except FileNotFoundError:
            skip_summary["disappeared"] = skip_summary["disappeared"] + 1
            skip_summary["disappeared"].append(path)
    try:
        base = base_dir.resolve()
        kept_sorted = sorted(kept_files, key = lambda p : p.resolve().relative_to(base).as_posix())
    except Exception:
        kept_sorted = sorted(kept_files, key = lambda p : str(p.resolve()))
    
    if limit is  not None:
        kept_sorted = kept_sorted[: int(limit)]
    
    return kept_sorted, skip_summary


def filter_excluded_files(base_dir : Path, 
                          files : list[Path], 
                          exclude_names : Optional[list[str]], 
                          case_insensitive : bool = False) -> tuple[list[Path], list[str]]:
    if not exclude_names:
        return files, []
    
    base = base_dir.resolve()
    
    rel_lookup : dict[str, Path] = {}
    name_lookup : dict[str, list[Path]] = {}
    
    for file_path in files:
        rel_posix = file_path.resolve().relative_to(base).as_posix()
        rel_lookup[rel_posix] = file_path
        
        filename_key = file_path.name.lower() if case_insensitive else file_path.name
        name_lookup.setdefault(filename_key, []).append(file_path)
    
    to_exclude : set[Path] = set()
    
    matched_exclusions : list[str] = []
    
    for raw_entry in exclude_names:
        if raw_entry is None:
            continue
        
        entry = raw_entry.strip()
        if not entry:
            continue
        
        has_slash = ("/" in entry) or ("\\" in entry)
        
        if has_slash:
            rel_norm = Path(entry.replace("\\", "/")).as_posix()
            
            match_path = rel_lookup.get(rel_norm)
            if match_path:
                to_exclude.add(match_path)
                matched_exclusions.append(raw_entry)
        else:
            key = entry.lower() if case_insensitive else entry
            matched_paths = name_lookup.get(key, [])
            
            if matched_paths:
                for p in matched_paths:
                    to_exclude.add(p)
                matched_exclusions.append(raw_entry)
    
    kept_files = [p for p in files if p not in to_exclude]
    return kept_files, matched_exclusions


def collect_files_by_patterns(base_dir : Path, include_globs : list[str]) -> list[Path]:
    if not include_globs:
        raise ValueError("mode = by_patterns requires non-empty 'include_globs'")
    
    root = base_dir.resolve()
    found : set[Path] = set()
    
    for pat in include_globs:
        if not pat or not str(pat).strip():
            continue
        
        normalized = pat.replace("\\", "/").strip()
        if normalized.startswith("/") or re.match(r"^[a-zA-Z]:[/\\\\]", normalized):
            raise ValueError(f"Absolute patterns are not allowed : '{pat}'")
        
        for rel in glob(normalized, root_dir = str(root), recursive = True):
            candidate = (root / rel).resolve()
            if candidate.is_file() and is_path_within(root, candidate):
                found.add(candidate)
    return sorted(found)
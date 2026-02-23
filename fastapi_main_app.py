# In-built packages (Standard Library modules)
from pathlib import Path

# External packages
from starlette import status
from fastapi.concurrency import run_in_threadpool
from fastapi import FastAPI, APIRouter, HTTPException

# Our Own Imports
from business_logic.schemas import IndexDirectoryRequest, IndexMode
from business_logic.utils import apply_guardrails, collect_all_files, collect_files_by_names, collect_files_by_extensions, collect_files_by_patterns, filter_excluded_files, get_allowed_extensions



app = FastAPI()

# router = APIRouter(prefix = "TEST_VERSION", tags = ["Knowledge Handler"])

@app.post("/directory/", status_code = status.HTTP_200_OK)
async def index_directory(payload : IndexDirectoryRequest):
    try:
        base_dir = Path(payload.directory).resolve()
        
        result = {}
        files_found : list[Path] = []
        unresolved_names : list[str] = []
        
        if payload.mode == IndexMode.all:
            files_found = await run_in_threadpool(collect_all_files, directory = base_dir)
        elif payload.mode == IndexMode.by_types:
            if not payload.file_types:
                raise HTTPException(status_code = status.HTTP_400_BAD_REQUEST, detail = "mode = by_types requires non-empty 'file_types'")
            allowed_exts = get_allowed_extensions(payload.file_types)
            
            files_found = await run_in_threadpool(collect_files_by_extensions, directory = base_dir, extensions = allowed_exts)
        elif payload.mode == IndexMode.by_names:
            if not payload.file_names:
                raise HTTPException(status_code = status.HTTP_400_BAD_REQUEST, detail = "mode = by_names requires non-empty 'file_names'")
            
            resolved_files, unresolved_names = await run_in_threadpool(collect_files_by_names, base_dir = base_dir, 
                                                                       requested_names = payload.file_names, 
                                                                       case_insensitive = payload.case_insensitive, 
                                                                       duplicate_policy = payload.duplicate_policy)
            
            files_found = resolved_files
            
            result["total_requested_names"] = len(payload.file_names)
            result["missing_names"] = unresolved_names
            
        elif payload.mode == IndexMode.by_patterns:
            if not payload.include_globs:
                raise HTTPException(status_code = status.HTTP_400_BAD_REQUEST, detail = "mode = by_patterns requires non-empty 'include_globs'")
            files_found = await run_in_threadpool(collect_files_by_patterns, base_dir = base_dir, include_globs = payload.include_globs)
        else:
            raise HTTPException(status_code = status.HTTP_400_BAD_REQUEST, detail = "Unsupported mode for this route")
        
        files_after_exclude, matched_exclusions = await run_in_threadpool(filter_excluded_files, 
                                                                          base_dir = base_dir, 
                                                                          files = files_found, 
                                                                          exclude_names = payload.exclude_names, 
                                                                          case_insensitive = payload.case_insensitive)
        
        files_kept, skip_summary = await run_in_threadpool(apply_guardrails, 
                                                           base_dir = base_dir, 
                                                           files = files_after_exclude, 
                                                           max_file_size_mb = payload.max_file_size_mb, 
                                                           modified_after = payload.modified_after, 
                                                           modified_before = payload.modified_before, 
                                                           limit = payload.limit)
        
        rel_paths = sorted([p.resolve().relative_to(base_dir).as_posix() for p in files_kept])
        
        result.update({
            "total_candidates" : len(files_found), 
            "excluded_names" : payload.exclude_names or [], 
            "excluded_names_matched" : matched_exclusions, 
            "post_exclude_candidates" : len(files_after_exclude), 
            "total_selected" : len(rel_paths), 
            "selected_files" : rel_paths, 
            "skipped" : skip_summary, 
            "selected_files_path" : files_kept
        })
        
        return result
    
    except HTTPException:
        raise
    except ValueError as ve:
        raise HTTPException(status_code = status.HTTP_400_BAD_REQUEST, detail = str(ve))
    except Exception as ex:
        raise HTTPException(status_code = status.HTTP_500_INTERNAL_SERVER_ERROR, detail = f"Internal error : {ex}")
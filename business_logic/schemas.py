# In-built packages (Standard Library modules)
from enum import Enum
from typing import Optional
from datetime import datetime

# External packages
from pydantic import BaseModel, Field, DirectoryPath, PositiveFloat

# Our Own Imports


class IndexMode(str, Enum):
    all = "all"
    by_types = "by_types"
    by_names = "by_names"
    by_patterns = "by_patterns"


class FileType(str, Enum):
    docx = "docx"
    xlsx = "xlsx"
    pptx = "pptx"
    txt = "txt"
    pdf = "pdf"
    md = "md"
    csv = "csv"
    json = "json"
    html = "html"
    png = "png"
    jpg = "jpg"
    jpeg = "jpeg"


class DuplicatePolicy(str, Enum):
    error = "error"
    first = "first"
    all = "all"


class IndexDirectoryRequest(BaseModel):
    # --- Required ---- #
    directory : DirectoryPath = Field(description = "Root directory to scan for files to index")
    
    # --- Selection Mode --- #
    mode : IndexMode = Field(default = IndexMode.all, description = "How to select files : all, by_types, by_names, or by_patterns")
    
    # --- Filters depending on mode --- #
    file_types : Optional[set[FileType]] = Field(default = None, description = "Required when mode = by_types")
    file_names : Optional[list[str]] = Field(default = None, 
                                             description = "Specific file names (relative to directory) when mode = by_names", 
                                             examples = [["README.md", "docs/guide.docx"]])
    exclude_names : Optional[list[str]] = Field(default = None, 
                                                description = ("File names to exclude. Entries with '/' or '\\' are treated as relative paths; "
                                                                               "entries without slashes are treated as bare filenames and exclude any file "
                                                                               "with that name(respects case_insensitive)."), 
                                                examples = [["README.md", "docs/guide.docx"]])
    include_globs : Optional[list[str]] = Field(default = None, 
                                                description = "Glob patterns relative to 'directory' when mode = by_patterns. Examples : ['**/*.md', 'docs/**/*.pdf']", 
                                                examples = [["**/*.md", "docs/**/*.pdf"]])
    
    # --- by_names - specific behavior --- #
    case_insensitive : bool = Field(default = None, 
                                    description = "When mode = by_names and a name has no path parameters , match filenames case-insensitively")
    duplicate_policy : DuplicatePolicy =Field(default = DuplicatePolicy.all, 
                                              description = "How to handle multiple matches for a bare filename under the directory")
    
    # --- Guardrails --- #
    max_file_size_mb : Optional[PositiveFloat] = Field(default = None, description = "Skip files larger than this size (in MB)")
    modified_after : Optional[datetime] = Field(default = None, description = "Only include files modified strictly after this time")
    modified_before : Optional[datetime] = Field(default = None, description = "Only include files modified strictly before this time")
    limit : Optional[int] = Field(default = None, ge = 1, description = "Optional cap or number of files to process")
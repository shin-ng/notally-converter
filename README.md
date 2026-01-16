# Notally to Markdown Converter

A Python application that converts Notally backup files (SQLite database or SQL dump) to Markdown files.

## Features

- Converts Notally notes to individual Markdown files
- Preserves note metadata (title, timestamp, labels, folder, pinned status)
- Supports formatting conversion (bold, italic, strikethrough, code, links)
- Converts checklist items to Markdown task lists
- Handles both SQLite database files and SQL dump files
- Excludes trashed notes by default (optional flag to include them)
- Generates YAML front matter for each note

## Requirements

- Python 3.6 or higher
- No external dependencies (uses only Python standard library)

## Installation

1. Clone or download this repository
2. No additional installation required - uses Python standard library only

## Usage

### Basic Usage

```bash
python notally_to_markdown.py <backup_file> <output_directory>
```

### Examples

```bash
# Convert from SQLite database
python notally_to_markdown.py backup.db output/

# Convert from SQL dump file
python notally_to_markdown.py backup.sql output/

# Include trashed notes
python notally_to_markdown.py backup.db output/ --include-trashed
```

### Arguments

- `backup_file`: Path to your Notally backup file (SQLite `.db` file or SQL `.sql` dump)
- `output_dir`: Directory where Markdown files will be saved
- `--include-trashed`: (Optional) Include notes that have been trashed

## Output Format

Each note is exported as a separate Markdown file with:

1. **YAML Front Matter** containing:
   - `id`: Note ID
   - `title`: Note title
   - `created`: Creation timestamp (ISO format)
   - `labels`: List of labels/tags (if any)
   - `folder`: Folder name (if any)
   - `pinned`: Whether the note is pinned
   - `type`: Note type (if available)

2. **Note Content** with:
   - Formatted text (bold, italic, strikethrough, code, links)
   - Checklist items converted to Markdown task lists

### Example Output

```markdown
---
id: 123
title: My Note
created: 2024-01-15T10:30:00
labels:
  - important
  - work
folder: Personal
pinned: true
---

This is a **bold** and *italic* note with a [link](https://example.com).

## Checklist

- [x] Completed task
- [ ] Pending task
```

## File Naming

Files are named using the pattern: `{sanitized_title}_{note_id}.md`

- Special characters are replaced with underscores
- Filenames are sanitized to be filesystem-safe
- If a note has no title, it uses "Untitled Note"

## Notes

- The application automatically detects whether the input is a SQLite database or SQL dump file
- Trashed notes are excluded by default unless `--include-trashed` is specified
- Formatting spans are applied to preserve text styling
- Checklist items are converted to Markdown task list format

## Troubleshooting

If you encounter issues:

1. **"BaseNote table not found"**: Make sure you're using a valid Notally backup file
2. **Encoding errors**: The script uses UTF-8 encoding. If you encounter encoding issues, ensure your backup file is valid
3. **Empty output**: Check that your backup file contains notes and that they're not all trashed (unless using `--include-trashed`)

## License

This project is provided as-is for personal use.

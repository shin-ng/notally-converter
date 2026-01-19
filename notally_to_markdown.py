#!/usr/bin/env python3
"""
Notally to Markdown Converter

Converts Notally backup files (SQLite database or SQL dump) to Markdown files.
Each note is exported as a separate .md file with YAML front matter.
"""

import os
import sys
import sqlite3
import json
import re
import argparse
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any


class NotallyConverter:
    """Converts Notally notes to Markdown format."""
    
    def __init__(self, db_path: str, output_dir: str, include_trashed: bool = False):
        """
        Initialize the converter.
        
        Args:
            db_path: Path to Notally SQLite database or dump file
            output_dir: Directory to save Markdown files
            include_trashed: Whether to include trashed notes
        """
        self.db_path = db_path
        self.output_dir = Path(output_dir)
        self.include_trashed = include_trashed
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
    def sanitize_filename(self, name: str, max_length: int = 100) -> str:
        """Sanitize a string to be used as a filename."""
        if not name:
            return "untitled"
        # Remove or replace invalid characters
        name = re.sub(r'[<>:"/\\|?*]', '_', name)
        # Remove leading/trailing spaces and dots
        name = name.strip(' .')
        # Limit length
        if len(name) > max_length:
            name = name[:max_length]
        return name or "untitled"
    
    def parse_timestamp(self, timestamp: Optional[int]) -> str:
        """Convert Unix timestamp to ISO format string."""
        if not timestamp:
            return ""
        try:
            # Notally timestamps are typically in milliseconds
            if timestamp > 1e10:
                dt = datetime.fromtimestamp(timestamp / 1000)
            else:
                dt = datetime.fromtimestamp(timestamp)
            return dt.isoformat()
        except (ValueError, OSError):
            return str(timestamp)
    
    def apply_spans(self, body: str, spans_json: Optional[str]) -> str:
        """
        Apply formatting spans to body text.
        
        Spans are typically stored as JSON with format:
        [{"start": int, "end": int, "type": str, ...}]
        """
        if not spans_json or not body:
            return body or ""
        
        try:
            spans = json.loads(spans_json)
            if not isinstance(spans, list) or not spans:
                return body
            
            # Sort spans by start position (reverse order for easier insertion)
            spans_sorted = sorted(spans, key=lambda s: s.get('start', 0), reverse=True)
            
            # Apply formatting from end to start to preserve positions
            result = body
            for span in spans_sorted:
                start = span.get('start', 0)
                end = span.get('end', 0)
                span_type = span.get('type', '').lower()
                
                if start < 0 or end > len(body) or start >= end:
                    continue
                
                segment = body[start:end]
                
                # Apply Markdown formatting based on type
                if span_type == 'bold':
                    formatted = f"**{segment}**"
                elif span_type == 'italic':
                    formatted = f"*{segment}*"
                elif span_type == 'strikethrough':
                    formatted = f"~~{segment}~~"
                elif span_type == 'monospace' or span_type == 'code':
                    formatted = f"`{segment}`"
                elif span_type == 'link' and 'href' in span:
                    formatted = f"[{segment}]({span['href']})"
                else:
                    formatted = segment
                
                result = result[:start] + formatted + result[end:]
            
            return result
        except (json.JSONDecodeError, KeyError, TypeError) as e:
            print(f"Warning: Could not parse spans: {e}", file=sys.stderr)
            return body
    
    def parse_items(self, items_json: Optional[str]) -> str:
        """
        Convert checklist items to Markdown format.
        
        Items are typically stored as JSON with format:
        [{"text": str, "checked": bool}, ...] or [{"body": str, "checked": bool}, ...]
        """
        if not items_json:
            return ""
        
        try:
            items = json.loads(items_json)
            if not isinstance(items, list):
                return ""
            
            md_items = []
            for item in items:
                # Support both 'text' (checklists) and 'body' (LIST notes) fields
                text = item.get('text') or item.get('body', '')
                checked = item.get('checked', False)
                if checked:
                    md_items.append(f"- [x] {text}")
                else:
                    md_items.append(f"- [ ] {text}")
            
            return "\n".join(md_items)
        except (json.JSONDecodeError, KeyError, TypeError) as e:
            print(f"Warning: Could not parse items: {e}", file=sys.stderr)
            return ""
    
    def parse_labels(self, labels_json: Optional[str]) -> List[str]:
        """Parse labels from JSON string."""
        if not labels_json:
            return []
        
        try:
            labels = json.loads(labels_json)
            if isinstance(labels, list):
                return [str(label) for label in labels]
            return []
        except (json.JSONDecodeError, TypeError):
            return []
    
    def load_from_database(self) -> List[Dict[str, Any]]:
        """Load notes from SQLite database file."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Try to get table schema first
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [row[0] for row in cursor.fetchall()]
        
        if 'BaseNote' not in tables:
            print(f"Warning: 'BaseNote' table not found. Available tables: {tables}", file=sys.stderr)
            conn.close()
            return []
        
        # Get column names
        cursor.execute("PRAGMA table_info(BaseNote)")
        columns = [row[1] for row in cursor.fetchall()]
        
        # Build SELECT query
        select_cols = ['id', 'title', 'timestamp', 'labels', 'folder', 'pinned', 'body', 'spans', 'items', 'type']
        available_cols = [col for col in select_cols if col in columns]
        
        query = f"SELECT {', '.join(available_cols)} FROM BaseNote"
        
        # Filter trashed notes if needed
        if not self.include_trashed and 'type' in columns:
            query += " WHERE type != 'trashed' OR type IS NULL"
        
        cursor.execute(query)
        rows = cursor.fetchall()
        
        notes = []
        for row in rows:
            note = {col: row[col] if col in row.keys() else None for col in available_cols}
            notes.append(note)
        
        conn.close()
        return notes
    
    def load_from_dump(self) -> List[Dict[str, Any]]:
        """Load notes from SQLite dump file."""
        # Create a temporary in-memory database
        conn = sqlite3.connect(':memory:')
        cursor = conn.cursor()
        
        # Read and execute the dump file
        with open(self.db_path, 'r', encoding='utf-8', errors='ignore') as f:
            dump_sql = f.read()
        
        # Execute the dump SQL
        try:
            cursor.executescript(dump_sql)
        except sqlite3.Error as e:
            print(f"Error executing dump file: {e}", file=sys.stderr)
            conn.close()
            return []
        
        # Now query the BaseNote table
        try:
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = [row[0] for row in cursor.fetchall()]
            
            if 'BaseNote' not in tables:
                print(f"Warning: 'BaseNote' table not found. Available tables: {tables}", file=sys.stderr)
                conn.close()
                return []
            
            # Get column names
            cursor.execute("PRAGMA table_info(BaseNote)")
            columns = [row[1] for row in cursor.fetchall()]
            
            # Build SELECT query
            select_cols = ['id', 'title', 'timestamp', 'labels', 'folder', 'pinned', 'body', 'spans', 'items', 'type']
            available_cols = [col for col in select_cols if col in columns]
            
            query = f"SELECT {', '.join(available_cols)} FROM BaseNote"
            
            if not self.include_trashed and 'type' in columns:
                query += " WHERE type != 'trashed' OR type IS NULL"
            
            cursor.execute(query)
            rows = cursor.fetchall()
            
            # Convert rows to dictionaries
            notes = []
            for row in rows:
                note = {}
                for i, col in enumerate(available_cols):
                    note[col] = row[i]
                notes.append(note)
            
            conn.close()
            return notes
        except sqlite3.Error as e:
            print(f"Error querying dump file: {e}", file=sys.stderr)
            conn.close()
            return []
    
    def load_notes(self) -> List[Dict[str, Any]]:
        """Load notes from database or dump file."""
        if not os.path.exists(self.db_path):
            raise FileNotFoundError(f"Backup file not found: {self.db_path}")
        
        # Check if it's a SQLite database or dump file
        try:
            # Try to open as SQLite database first
            conn = sqlite3.connect(self.db_path)
            conn.close()
            return self.load_from_database()
        except sqlite3.Error:
            # If that fails, try as dump file
            return self.load_from_dump()
    
    def note_to_markdown(self, note: Dict[str, Any]) -> str:
        """Convert a note dictionary to Markdown format."""
        # Extract metadata
        note_id = note.get('id', 'unknown')
        title = note.get('title') or 'Untitled Note'
        timestamp = note.get('timestamp')
        labels = self.parse_labels(note.get('labels'))
        folder = note.get('folder') or ''
        pinned = bool(note.get('pinned', False))
        note_type = note.get('type', '')
        
        # Build YAML front matter
        front_matter = {
            'created': self.parse_timestamp(timestamp),
        }
        
        if labels:
            front_matter['labels'] = labels
        if pinned:
            front_matter['pinned'] = pinned
        if note_type:
            front_matter['type'] = note_type
        
        # Convert front matter to YAML
        yaml_content = "---\n"
        for key, value in front_matter.items():
            if isinstance(value, list):
                yaml_content += f"{key}:\n"
                for item in value:
                    yaml_content += f"  - {item}\n"
            elif isinstance(value, bool):
                yaml_content += f"{key}: {str(value).lower()}\n"
            else:
                yaml_content += f"{key}: {value}\n"
        yaml_content += "---\n\n"
        
        # Process body content
        body = note.get('body') or ''
        
        # Apply formatting spans
        body = self.apply_spans(body, note.get('spans'))
        
        # Process checklist items
        items_md = self.parse_items(note.get('items'))
        
        # Combine body and items
        if items_md:
            if body:
                content = f"{body}\n\n## Checklist\n\n{items_md}"
            else:
                content = f"## Checklist\n\n{items_md}"
        else:
            content = body
        
        # Combine front matter and content
        markdown = yaml_content + content
        
        return markdown
    
    def export(self) -> int:
        """Export all notes to Markdown files."""
        try:
            notes = self.load_notes()
        except Exception as e:
            print(f"Error loading notes: {e}", file=sys.stderr)
            return 1
        
        if not notes:
            print("No notes found to export.", file=sys.stderr)
            return 1
        
        exported_count = 0
        
        for note in notes:
            try:
                # Generate filename
                title = note.get('title') or 'Untitled Note'
                note_id = note.get('id', 'unknown')
                folder = note.get('folder', '')
                safe_title = self.sanitize_filename(title)
                
                # Add "DELETED" prefix if folder is "DELETED"
                if folder == 'DELETED':
                    filename = f"DELETED_{safe_title}_{note_id}.md"
                else:
                    filename = f"{safe_title}_{note_id}.md"
                filepath = self.output_dir / filename
                
                # Convert to Markdown
                markdown = self.note_to_markdown(note)
                
                # Write file
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(markdown)
                
                exported_count += 1
                print(f"Exported: {filename}")
                
            except Exception as e:
                print(f"Error exporting note {note.get('id', 'unknown')}: {e}", file=sys.stderr)
        
        print(f"\nSuccessfully exported {exported_count} note(s) to {self.output_dir}")
        return 0


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='Convert Notally backup files to Markdown format',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s backup.db output/
  %(prog)s backup.sql output/ --include-trashed
        """
    )
    parser.add_argument(
        'backup_file',
        help='Path to Notally SQLite database or SQL dump file'
    )
    parser.add_argument(
        'output_dir',
        help='Output directory for Markdown files'
    )
    parser.add_argument(
        '--include-trashed',
        action='store_true',
        help='Include trashed notes in export'
    )
    
    args = parser.parse_args()
    
    converter = NotallyConverter(
        db_path=args.backup_file,
        output_dir=args.output_dir,
        include_trashed=args.include_trashed
    )
    
    sys.exit(converter.export())


if __name__ == '__main__':
    main()

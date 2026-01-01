"""
Canvas Renderer - Structured Output System
Deterministic block rendering for UI components with animations
"""
import json
import re
import logging
from typing import Dict, List, Optional, Any, Union
from datetime import datetime
from pydantic import BaseModel, Field
from enum import Enum

logger = logging.getLogger(__name__)

class BlockType(str, Enum):
    HEADING = "heading"
    PARAGRAPH = "paragraph"
    TABLE = "table"
    CHART = "chart"
    CODE = "code"
    MEDIA = "media"
    LIST = "list"
    QUOTE = "quote"
    METADATA = "metadata"

class AnimationType(str, Enum):
    FADE_IN = "fade_in"
    SLIDE_UP = "slide_up"
    SLIDE_LEFT = "slide_left"
    SCALE_IN = "scale_in"
    TYPEWRITER = "typewriter"
    STAGGER = "stagger"

class CanvasBlock(BaseModel):
    id: str
    type: BlockType
    content: Union[str, Dict[str, Any]]
    metadata: Dict[str, Any] = {}
    animation: AnimationType = AnimationType.FADE_IN
    delay: float = 0.0
    duration: float = 0.5
    order: int = 0

class CanvasPage(BaseModel):
    id: str
    title: str
    blocks: List[CanvasBlock]
    metadata: Dict[str, Any] = {}
    created_at: datetime
    confidence_score: Optional[float] = None

class CanvasRenderer:
    """Canvas Renderer - Structured block rendering system"""
    
    def __init__(self):
        self.block_patterns = {
            BlockType.HEADING: [
                r'^#{1,6}\s+(.+)$',
                r'^\*\*(.+)\*\*$',
                r'^##\s+(.+)$'
            ],
            BlockType.CODE: [
                r'^```(\w+)?\n(.+?)\n```$',
                r'^`([^`]+)`$'
            ],
            BlockType.TABLE: [
                r'^\|(.+)\|$',
                r'^\|[-\s\|]+\|$'
            ],
            BlockType.LIST: [
                r'^[\*\-\+]\s+(.+)$',
                r'^\d+\.\s+(.+)$'
            ],
            BlockType.QUOTE: [
                r'^>\s+(.+)$'
            ],
            BlockType.CHART: [
                r'^\[CHART\]\s*(.+)$',
                r'^\[GRAPH\]\s*(.+)$'
            ],
            BlockType.MEDIA: [
                r'^\[MEDIA\]\s*(.+)$',
                r'^\[IMAGE\]\s*(.+)$'
            ]
        }
        
        self.animation_presets = {
            BlockType.HEADING: AnimationType.SLIDE_UP,
            BlockType.PARAGRAPH: AnimationType.FADE_IN,
            BlockType.TABLE: AnimationType.SCALE_IN,
            BlockType.CHART: AnimationType.STAGGER,
            BlockType.CODE: AnimationType.TYPEWRITER,
            BlockType.MEDIA: AnimationType.FADE_IN,
            BlockType.LIST: AnimationType.STAGGER,
            BlockType.QUOTE: AnimationType.SLIDE_LEFT
        }

    def render_content(self, content: str, confidence_score: Optional[float] = None) -> CanvasPage:
        """Render content into structured canvas blocks"""
        blocks = []
        lines = content.split('\n')
        current_block = None
        block_counter = 0
        
        i = 0
        while i < len(lines):
            line = lines[i].strip()
            
            if not line:
                i += 1
                continue
            
            # Detect block type
            block_type, parsed_content = self._detect_block_type(line, lines, i)
            
            if block_type:
                # Create canvas block
                block = CanvasBlock(
                    id=f"block_{block_counter}",
                    type=block_type,
                    content=parsed_content,
                    animation=self.animation_presets.get(block_type, AnimationType.FADE_IN),
                    delay=block_counter * 0.1,  # Stagger animations
                    order=block_counter
                )
                
                # Add metadata based on block type
                block.metadata = self._generate_block_metadata(block_type, parsed_content)
                
                blocks.append(block)
                block_counter += 1
                
                # Skip processed lines for multi-line blocks
                if block_type == BlockType.CODE and '```' in line:
                    # Find closing code block
                    j = i + 1
                    while j < len(lines) and '```' not in lines[j]:
                        j += 1
                    i = j + 1
                    continue
                elif block_type == BlockType.TABLE:
                    # Skip table rows
                    j = i + 1
                    while j < len(lines) and '|' in lines[j]:
                        j += 1
                    i = j
                    continue
                else:
                    i += 1
            else:
                # Treat as paragraph
                paragraph_content = line
                block = CanvasBlock(
                    id=f"block_{block_counter}",
                    type=BlockType.PARAGRAPH,
                    content=paragraph_content,
                    animation=AnimationType.FADE_IN,
                    delay=block_counter * 0.05,
                    order=block_counter
                )
                blocks.append(block)
                block_counter += 1
                i += 1
        
        # Create canvas page
        page = CanvasPage(
            id=f"page_{datetime.now().timestamp()}",
            title=self._extract_title(blocks),
            blocks=blocks,
            created_at=datetime.now(),
            confidence_score=confidence_score
        )
        
        return page

    def _detect_block_type(self, line: str, all_lines: List[str], current_index: int) -> tuple[Optional[BlockType], Union[str, Dict[str, Any]]]:
        """Detect block type and parse content"""
        
        # Check each block type pattern
        for block_type, patterns in self.block_patterns.items():
            for pattern in patterns:
                match = re.match(pattern, line, re.MULTILINE | re.DOTALL)
                if match:
                    return self._parse_block_content(block_type, match, all_lines, current_index)
        
        return None, line

    def _parse_block_content(self, block_type: BlockType, match, all_lines: List[str], current_index: int) -> tuple[BlockType, Union[str, Dict[str, Any]]]:
        """Parse content based on block type"""
        
        if block_type == BlockType.HEADING:
            content = match.group(1) if match.groups() else match.group(0)
            # Determine heading level
            if match.group(0).startswith('######'):
                level = 6
            elif match.group(0).startswith('#####'):
                level = 5
            elif match.group(0).startswith('####'):
                level = 4
            elif match.group(0).startswith('###'):
                level = 3
            elif match.group(0).startswith('##'):
                level = 2
            elif match.group(0).startswith('#'):
                level = 1
            else:
                level = 2  # Default for **bold**
            
            return block_type, {
                "text": content,
                "level": level
            }
        
        elif block_type == BlockType.CODE:
            if '```' in match.group(0):
                # Multi-line code block
                language = match.group(1) if match.group(1) else "text"
                code_content = match.group(2) if len(match.groups()) > 1 else ""
                
                # Extract full code block
                j = current_index + 1
                code_lines = [code_content]
                while j < len(all_lines) and '```' not in all_lines[j]:
                    code_lines.append(all_lines[j])
                    j += 1
                
                return block_type, {
                    "language": language,
                    "code": '\n'.join(code_lines),
                    "lines": len(code_lines)
                }
            else:
                # Inline code
                return block_type, {
                    "code": match.group(1),
                    "inline": True
                }
        
        elif block_type == BlockType.TABLE:
            # Parse table row
            cells = [cell.strip() for cell in match.group(1).split('|')]
            return block_type, {
                "cells": cells,
                "row_type": "header" if all('-' in cell or not cell for cell in cells) else "data"
            }
        
        elif block_type == BlockType.LIST:
            content = match.group(1)
            if match.group(0).startswith(('1.', '2.', '3.', '4.', '5.', '6.', '7.', '8.', '9.')):
                list_type = "ordered"
            else:
                list_type = "unordered"
            
            return block_type, {
                "content": content,
                "list_type": list_type
            }
        
        elif block_type == BlockType.QUOTE:
            return block_type, {
                "text": match.group(1),
                "type": "blockquote"
            }
        
        elif block_type == BlockType.CHART:
            # Parse chart specification
            chart_spec = match.group(1)
            chart_data = self._parse_chart_spec(chart_spec)
            
            return block_type, chart_data
        
        elif block_type == BlockType.MEDIA:
            # Parse media specification
            media_spec = match.group(1)
            media_data = self._parse_media_spec(media_spec)
            
            return block_type, media_data
        
        else:
            return block_type, match.group(0)

    def _parse_chart_spec(self, spec: str) -> Dict[str, Any]:
        """Parse chart specification"""
        # Default chart data
        chart_data = {
            "type": "bar",
            "data": [10, 20, 30, 40],
            "labels": ["A", "B", "C", "D"],
            "title": "Chart"
        }
        
        # Parse key-value pairs
        pairs = [pair.strip() for pair in spec.split() if ':' in pair]
        for pair in pairs:
            key, value = pair.split(':', 1)
            key = key.strip()
            value = value.strip()
            
            if key == "type":
                chart_data["type"] = value
            elif key == "data":
                try:
                    chart_data["data"] = json.loads(value)
                except:
                    chart_data["data"] = [int(x) for x in value.split(',')]
            elif key == "labels":
                chart_data["labels"] = [x.strip() for x in value.split(',')]
            elif key == "title":
                chart_data["title"] = value.strip('"')
        
        return chart_data

    def _parse_media_spec(self, spec: str) -> Dict[str, Any]:
        """Parse media specification"""
        media_data = {
            "type": "image",
            "url": "",
            "alt": "",
            "caption": ""
        }
        
        # Parse key-value pairs
        pairs = [pair.strip() for pair in spec.split() if ':' in pair]
        for pair in pairs:
            key, value = pair.split(':', 1)
            key = key.strip()
            value = value.strip()
            
            if key == "type":
                media_data["type"] = value
            elif key == "url":
                media_data["url"] = value.strip('"')
            elif key == "alt":
                media_data["alt"] = value.strip('"')
            elif key == "caption":
                media_data["caption"] = value.strip('"')
        
        return media_data

    def _generate_block_metadata(self, block_type: BlockType, content: Union[str, Dict[str, Any]]) -> Dict[str, Any]:
        """Generate metadata for block"""
        metadata = {
            "rendered_at": datetime.now().isoformat(),
            "word_count": 0,
            "character_count": 0
        }
        
        if block_type == BlockType.HEADING and isinstance(content, dict):
            metadata.update({
                "level": content.get("level", 2),
                "word_count": len(content.get("text", "").split()),
                "character_count": len(content.get("text", ""))
            })
        
        elif block_type == BlockType.PARAGRAPH and isinstance(content, str):
            metadata.update({
                "word_count": len(content.split()),
                "character_count": len(content)
            })
        
        elif block_type == BlockType.CODE and isinstance(content, dict):
            code_text = content.get("code", "")
            metadata.update({
                "language": content.get("language", "text"),
                "lines": content.get("lines", 1),
                "character_count": len(code_text),
                "inline": content.get("inline", False)
            })
        
        elif block_type == BlockType.TABLE and isinstance(content, dict):
            metadata.update({
                "columns": len(content.get("cells", [])),
                "row_type": content.get("row_type", "data")
            })
        
        elif block_type == BlockType.LIST and isinstance(content, dict):
            metadata.update({
                "list_type": content.get("list_type", "unordered"),
                "word_count": len(content.get("content", "").split())
            })
        
        elif block_type == BlockType.CHART and isinstance(content, dict):
            metadata.update({
                "chart_type": content.get("type", "bar"),
                "data_points": len(content.get("data", [])),
                "interactive": True
            })
        
        elif block_type == BlockType.MEDIA and isinstance(content, dict):
            metadata.update({
                "media_type": content.get("type", "image"),
                "has_url": bool(content.get("url")),
                "has_caption": bool(content.get("caption"))
            })
        
        return metadata

    def _extract_title(self, blocks: List[CanvasBlock]) -> str:
        """Extract title from blocks"""
        for block in blocks:
            if block.type == BlockType.HEADING and isinstance(block.content, dict):
                if block.content.get("level", 2) <= 2:
                    return block.content.get("text", "Untitled")
        
        return "Untitled"

    def render_to_json(self, page: CanvasPage) -> str:
        """Render canvas page to JSON"""
        return page.json(indent=2)

    def render_to_html(self, page: CanvasPage) -> str:
        """Render canvas page to HTML with animation classes"""
        html_parts = ['<div class="canvas-page">']
        
        # Add title if available
        if page.title != "Untitled":
            html_parts.append(f'<h1 class="page-title">{page.title}</h1>')
        
        # Add confidence score if available
        if page.confidence_score is not None:
            html_parts.append(f'<div class="confidence-score">Confidence: {page.confidence_score:.1f}%</div>')
        
        # Render blocks
        for block in page.blocks:
            html_parts.append(self._render_block_to_html(block))
        
        html_parts.append('</div>')
        return '\n'.join(html_parts)

    def _render_block_to_html(self, block: CanvasBlock) -> str:
        """Render individual block to HTML"""
        animation_class = f"animate-{block.animation.value}"
        style = f"animation-delay: {block.delay}s; animation-duration: {block.duration}s;"
        
        if block.type == BlockType.HEADING and isinstance(block.content, dict):
            level = block.content.get("level", 2)
            text = block.content.get("text", "")
            return f'<h{level} class="canvas-heading {animation_class}" style="{style}">{text}</h{level}>'
        
        elif block.type == BlockType.PARAGRAPH:
            return f'<p class="canvas-paragraph {animation_class}" style="{style}">{block.content}</p>'
        
        elif block.type == BlockType.CODE and isinstance(block.content, dict):
            language = block.content.get("language", "text")
            code = block.content.get("code", "")
            if block.content.get("inline", False):
                return f'<code class="canvas-code-inline {animation_class}" style="{style}">{code}</code>'
            else:
                return f'<pre class="canvas-code-block {animation_class}" style="{style}"><code class="language-{language}">{code}</code></pre>'
        
        elif block.type == BlockType.LIST and isinstance(block.content, dict):
            content = block.content.get("content", "")
            list_type = block.content.get("list_type", "unordered")
            tag = "ol" if list_type == "ordered" else "ul"
            return f'<{tag} class="canvas-list {animation_class}" style="{style}"><li>{content}</li></{tag}>'
        
        elif block.type == BlockType.QUOTE and isinstance(block.content, dict):
            text = block.content.get("text", "")
            return f'<blockquote class="canvas-quote {animation_class}" style="{style}">{text}</blockquote>'
        
        elif block.type == BlockType.CHART and isinstance(block.content, dict):
            # Chart placeholder - in real implementation, would use charting library
            chart_type = block.content.get("type", "bar")
            title = block.content.get("title", "Chart")
            return f'<div class="canvas-chart {animation_class}" style="{style}" data-chart-type="{chart_type}" data-chart-data=\'{json.dumps(block.content)}\'><div class="chart-placeholder">{title}</div></div>'
        
        elif block.type == BlockType.MEDIA and isinstance(block.content, dict):
            media_type = block.content.get("type", "image")
            url = block.content.get("url", "")
            alt = block.content.get("alt", "")
            caption = block.content.get("caption", "")
            
            if media_type == "image" and url:
                html = f'<img class="canvas-image {animation_class}" style="{style}" src="{url}" alt="{alt}" />'
                if caption:
                    html += f'<figcaption class="media-caption">{caption}</figcaption>'
                return f'<figure class="canvas-media">{html}</figure>'
            else:
                return f'<div class="canvas-media-placeholder {animation_class}" style="{style}">Media: {media_type}</div>'
        
        else:
            return f'<div class="canvas-block {animation_class}" style="{style}">{block.content}</div>'

    def get_animation_css(self) -> str:
        """Get CSS animations for canvas blocks"""
        return """
        .canvas-page {
            max-width: 800px;
            margin: 0 auto;
            padding: 20px;
        }
        
        .animate-fade_in {
            animation: fadeIn 0.5s ease-in-out forwards;
            opacity: 0;
        }
        
        .animate-slide_up {
            animation: slideUp 0.6s ease-out forwards;
            transform: translateY(20px);
            opacity: 0;
        }
        
        .animate-slide_left {
            animation: slideLeft 0.5s ease-out forwards;
            transform: translateX(-20px);
            opacity: 0;
        }
        
        .animate-scale_in {
            animation: scaleIn 0.4s ease-out forwards;
            transform: scale(0.9);
            opacity: 0;
        }
        
        .animate-typewriter {
            animation: typewriter 2s steps(40) forwards;
            overflow: hidden;
            white-space: nowrap;
            border-right: 2px solid;
        }
        
        .animate-stagger {
            animation: fadeIn 0.3s ease-in-out forwards;
            opacity: 0;
        }
        
        @keyframes fadeIn {
            to { opacity: 1; }
        }
        
        @keyframes slideUp {
            to { transform: translateY(0); opacity: 1; }
        }
        
        @keyframes slideLeft {
            to { transform: translateX(0); opacity: 1; }
        }
        
        @keyframes scaleIn {
            to { transform: scale(1); opacity: 1; }
        }
        
        @keyframes typewriter {
            to { width: 100%; }
        }
        
        .canvas-heading {
            margin: 20px 0 10px 0;
            color: #333;
            font-weight: 600;
        }
        
        .canvas-paragraph {
            margin: 10px 0;
            line-height: 1.6;
            color: #555;
        }
        
        .canvas-code-block {
            background: #f5f5f5;
            border-radius: 4px;
            padding: 15px;
            margin: 10px 0;
            overflow-x: auto;
        }
        
        .canvas-code-inline {
            background: #f0f0f0;
            padding: 2px 4px;
            border-radius: 3px;
            font-family: monospace;
        }
        
        .canvas-list {
            margin: 10px 0;
            padding-left: 20px;
        }
        
        .canvas-quote {
            border-left: 4px solid #ddd;
            padding-left: 15px;
            margin: 15px 0;
            font-style: italic;
            color: #666;
        }
        
        .canvas-chart {
            margin: 20px 0;
            padding: 20px;
            border: 1px solid #ddd;
            border-radius: 8px;
            background: #fafafa;
        }
        
        .canvas-media {
            margin: 15px 0;
        }
        
        .canvas-image {
            max-width: 100%;
            height: auto;
            border-radius: 8px;
        }
        
        .media-caption {
            text-align: center;
            font-size: 0.9em;
            color: #666;
            margin-top: 5px;
        }
        
        .confidence-score {
            background: #e8f5e8;
            color: #2d5a2d;
            padding: 5px 10px;
            border-radius: 4px;
            font-size: 0.9em;
            margin-bottom: 15px;
        }
        """

# Global canvas renderer instance
canvas_renderer = CanvasRenderer()

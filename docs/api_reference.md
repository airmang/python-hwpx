# API 참조

<!-- 이 파일은 scripts/generate_api_reference.py 가 tests/data/public_surface.json 에서 만든다. 손으로 고치지 않는다. -->

여기 실린 이름이 `python-hwpx` 7.x 가 지키는 공개 API 다. 이름과 시그니처는 공개 표면 락
(`tests/data/public_surface.json`)에서 오고, 설명은 코드의 docstring 에서 온다. 계약의 강도와 바뀌는 절차는
[안정 API 표면](stable-api.md)에 있다.

여기 없는 이름은 약속이 아니다. 밑줄로 시작하는 이름, `hwpx.oxml` 의 내부 클래스, 이 문서에 실리지 않은 모듈의
이름은 minor 릴리스에서도 바뀔 수 있다.

- [최상위 `hwpx`](#top)
- [`HwpxDocument`](#root)
- [이름공간 `doc.<이름>`](#namespaces)
- [문서 모델 `hwpx.model`](#model)
- [값 객체 `hwpx.objects`](#objects)
- [하위 모듈](#modules)

(top)=
## 최상위 `hwpx`

`from hwpx import ...` 로 가져오는 이름이다.

### `hwpx.BytePreservingPatchResult`

```{eval-rst}
.. autoclass:: hwpx.patch.BytePreservingPatchResult
   :members:
```

### `hwpx.DEFAULT_NAMESPACES`

상수 (`dict`).

### `hwpx.DOC_DIFF_REPORT_VERSION`

상수 (`str`).

### `hwpx.EditorOpenSafetyReport`

```{eval-rst}
.. autoclass:: hwpx.tools.package_validator.EditorOpenSafetyReport
   :members:
```

### `hwpx.FoundElement`

```{eval-rst}
.. autoclass:: hwpx.tools.object_finder.FoundElement
   :members:
```

### `hwpx.Hwp5ConversionWarning`

```{eval-rst}
.. autoclass:: hwpx.errors.Hwp5ConversionWarning
   :members:
```

### `hwpx.Hwp5Error`

```{eval-rst}
.. autoclass:: hwpx.errors.Hwp5Error
   :members:
```

### `hwpx.HwpxDocument`

아래 [`HwpxDocument`](#root) 절에 있다.

### `hwpx.HwpxError`

```{eval-rst}
.. autoclass:: hwpx.errors.HwpxError
   :members:
```

### `hwpx.HwpxPackage`

```{eval-rst}
.. autoclass:: hwpx.opc.package.HwpxPackage
   :members:
```

### `hwpx.MutationReport`

```{eval-rst}
.. autoclass:: hwpx.mutation_report.MutationReport
   :members:
```

### `hwpx.ObjectFinder`

```{eval-rst}
.. autoclass:: hwpx.tools.object_finder.ObjectFinder
   :members:
```

### `hwpx.PackageValidationReport`

```{eval-rst}
.. autoclass:: hwpx.tools.package_validator.PackageValidationReport
   :members:
```

### `hwpx.ParagraphInfo`

```{eval-rst}
.. autoclass:: hwpx.tools.text_extractor.ParagraphInfo
   :members:
```

### `hwpx.ParagraphTextPatch`

```{eval-rst}
.. autoclass:: hwpx.patch.ParagraphTextPatch
   :members:
```

### `hwpx.PatchApplied`

```{eval-rst}
.. autoclass:: hwpx.patch.PatchApplied
   :members:
```

### `hwpx.PatchSkipped`

```{eval-rst}
.. autoclass:: hwpx.patch.PatchSkipped
   :members:
```

### `hwpx.PreservationDowngradeError`

```{eval-rst}
.. autoclass:: hwpx.mutation_report.PreservationDowngradeError
   :members:
```

### `hwpx.QualityPolicy`

```{eval-rst}
.. autoclass:: hwpx.quality.policy.QualityPolicy
   :members:
```

### `hwpx.SavePipeline`

```{eval-rst}
.. autoclass:: hwpx.quality.save_pipeline.SavePipeline
   :members:
```

### `hwpx.SectionInfo`

```{eval-rst}
.. autoclass:: hwpx.tools.text_extractor.SectionInfo
   :members:
```

### `hwpx.TextExtractor`

```{eval-rst}
.. autoclass:: hwpx.tools.text_extractor.TextExtractor
   :members:
```

### `hwpx.VisualCompleteReport`

```{eval-rst}
.. autoclass:: hwpx.quality.report.VisualCompleteReport
   :members:
```

### `hwpx.__version__`

설치된 패키지의 버전 문자열.

### `hwpx.diff_paragraphs`

```{eval-rst}
.. autofunction:: hwpx.tools.doc_diff.diff_paragraphs
```

### `hwpx.doc_diff`

```{eval-rst}
.. autofunction:: hwpx.tools.doc_diff.doc_diff
```

### `hwpx.paragraph_patch`

```{eval-rst}
.. autofunction:: hwpx.patch.paragraph_patch
```

### `hwpx.validate_editor_open_safety`

```{eval-rst}
.. autofunction:: hwpx.tools.package_validator.validate_editor_open_safety
```

### `hwpx.validate_package`

```{eval-rst}
.. autofunction:: hwpx.tools.package_validator.validate_package
```

(root)=
## `HwpxDocument`

문서 하나. `HwpxDocument.open(...)` 이나 `HwpxDocument.new()` 로 얻는다.

```{eval-rst}
.. autoclass:: hwpx.document.HwpxDocument
   :members: add_heading, add_paragraph, add_picture, add_section, add_table, caret, close, conversion_report, fields, media, new, notes, open, oxml, package, page, paragraphs, parts, refs, remove_section, reset_caret, save, sections, set_caret, shapes, styles, tables, text, to_bytes, tracking, validate
   :special-members: __enter__, __exit__, __init__, __repr__
   :undoc-members:
```

(namespaces)=
## 이름공간 `doc.<이름>`

`HwpxDocument` 의 속성으로 닿는 기능 묶음이다. 클래스를 직접 만들지 않고 `doc.tables` 처럼 쓴다.

### `doc.styles`

```{eval-rst}
.. autoclass:: hwpx._document.ns.styles.StylesNamespace
   :members: add_numbering, all, apply_list_format, apply_paragraph_format, border_fill, border_fills, bullet, bullets, char_properties, char_property, ensure_border_fill, ensure_bullet, ensure_font, ensure_memo_shape, ensure_numbering, ensure_outline_styles, ensure_paragraph_format, ensure_run, ensure_style, ensure_tab_definition, font_face, fonts, get, items, keys, memo_shape, memo_shapes, misplaced_definitions, names, numbering, numberings, outline_level, outline_style, paragraph_properties, paragraph_property, put_definitions_in_id_order, remove_style, remove_unused_definitions, replace_font, resolve, set_char_property, set_numbering_level, set_style_format, tab_properties, tab_property, values
   :special-members: __contains__, __getitem__, __iter__, __len__
   :undoc-members:
```

### `doc.tables`

```{eval-rst}
.. autoclass:: hwpx._document.ns.tables.TablesNamespace
   :members: all, check_column_widths, delete_columns, delete_rows, fix_page_overflow, insert_columns, insert_rows, map, merge_cells, split_cell, with_nested
   :special-members: __getitem__, __iter__, __len__
   :undoc-members:
```

### `doc.fields`

```{eval-rst}
.. autoclass:: hwpx._document.ns.fields.FieldsNamespace
   :members: add, add_check_box, add_combo_box, add_edit_box, add_radio_button, all, buttons, cells, check_boxes, combo_boxes, edit_boxes, fill, fill_cell, fill_many, fill_text_box, formulas, radio_buttons, set_check_box, text_boxes
   :undoc-members:
```

### `doc.shapes`

```{eval-rst}
.. autoclass:: hwpx._document.ns.shapes.ShapesNamespace
   :members: add_arc, add_chart, add_composed_character, add_connector, add_container, add_curve, add_drop_cap, add_ellipse, add_equation, add_line, add_polygon, add_rectangle, add_ruby, composed_characters, equations, remove_unused_charts, rubies
   :undoc-members:
```

### `doc.media`

```{eval-rst}
.. autoclass:: hwpx._document.ns.media.MediaNamespace
   :members: add_image, images, pictures, remove_image, remove_unused_images, replace_picture
   :undoc-members:
```

### `doc.notes`

```{eval-rst}
.. autoclass:: hwpx._document.ns.notes.NotesNamespace
   :members: add_endnote, add_footnote, add_memo, attach, endnotes, footnotes, memos, remove_memo, set_memo_shape
   :undoc-members:
```

### `doc.refs`

```{eval-rst}
.. autoclass:: hwpx._document.ns.refs.RefsNamespace
   :members: add_bookmark, add_cross_reference, add_hyperlink, add_table_of_contents, bookmarks, cross_references, hyperlinks, tables_of_contents
   :undoc-members:
```

### `doc.tracking`

```{eval-rst}
.. autoclass:: hwpx._document.ns.tracking.TrackingNamespace
   :members: accept, add_change, author, authors, change, changes, delete, insert, reject, replace
   :undoc-members:
```

### `doc.page`

```{eval-rst}
.. autoclass:: hwpx._document.ns.page.PageNamespace
   :members: add_number_restart, add_page_hiding, auto_numbers, columns, endnote_shape, footer, footers, footnote_shape, grid, header, headers, line_numbers, margins, master_page_refs, number_restarts, page_border, page_hidings, page_number_controls, remove_footer, remove_header, remove_master_page_reference, set_columns, set_endnote_shape, set_footer, set_footnote_shape, set_grid, set_header, set_line_numbers, set_margins, set_master_page, set_page_border, set_page_number, set_size, set_start_numbers, set_text_direction, set_visibility, setup, size, start_numbers, text_direction, vertical_header_footer, visibility
   :undoc-members:
```

### `doc.text`

```{eval-rst}
.. autoclass:: hwpx._document.ns.text.TextNamespace
   :members: apply_changes, find, find_runs, highlight, highlight_span, highlights, iter_blocks, iter_objects, iter_paragraphs, iter_runs, outline, plain, replace
   :undoc-members:
```

### `doc.parts`

```{eval-rst}
.. autoclass:: hwpx._document.ns.parts.PartsNamespace
   :members: add_master_page, begin_numbers, clear_document_authors, clear_document_metadata, clear_preview, document_options, headers, histories, master_pages, metadata, remove_license_mark, remove_master_page, set_begin_numbers, set_document_metadata, set_document_options, set_paragraph_auto_spacing, settings, version
   :undoc-members:
```

(model)=
## 문서 모델 `hwpx.model`

문단·런·표처럼 문서 안의 것을 나타내는 객체다. `from hwpx.model import Paragraph` 로 가져온다. 구현 클래스의 이름은
다를 수 있고(예: `HwpxOxmlParagraph`), 약속은 `hwpx.model` 의 이름과 아래 멤버다.

### `hwpx.model.Document`

```{eval-rst}
.. autoclass:: hwpx.oxml.document_parts.HwpxOxmlDocument
   :members: add_paragraph, add_section, clear_layout_cache, copy_paragraph_range, headers, histories, insert_paragraphs, master_pages, paragraphs, remove_paragraph, remove_section, sections, version
   :undoc-members:
```

### `hwpx.model.DrawText`

```{eval-rst}
.. autoclass:: hwpx.oxml.objects.DrawText
   :members: add_paragraph, editable, name, paragraphs, text, text_margin
   :undoc-members:
```

### `hwpx.model.Equation`

```{eval-rst}
.. autoclass:: hwpx.oxml.objects.HwpxOxmlEquation
   :members: attributes, base_line, box_height, box_width, caption, copy_to, description, flip_horizontal, flip_vertical, font, font_size, height, locked, move_to, numbering_type, offset, out_margins, position, remove, resize, rotation, script, section, set_attribute, set_out_margins, set_position, tag, width, z_order
   :undoc-members:
```

### `hwpx.model.HeaderFooter`

```{eval-rst}
.. autoclass:: hwpx.oxml.section_story.HwpxOxmlSectionHeaderFooter
   :members: add_page_number_field, add_paragraph, add_run, clear_content, id, kind, page_type, set_content, set_simple_text_preserving, text
   :undoc-members:
```

### `hwpx.model.HeaderPart`

```{eval-rst}
.. autoclass:: hwpx.oxml.header_part.HwpxOxmlHeader
   :members: border_fill, border_fills, bullet, bullets, memo_shape, memo_shapes, paragraph_properties, paragraph_property, style, styles, track_change, track_change_author, track_change_authors, track_changes
   :undoc-members:
```

### `hwpx.model.History`

```{eval-rst}
.. autoclass:: hwpx.oxml.simple_parts.HwpxOxmlHistory
```

### `hwpx.model.InlineObject`

```{eval-rst}
.. autoclass:: hwpx.oxml.objects.HwpxOxmlInlineObject
   :members: attributes, box_height, box_width, caption, copy_to, description, flip_horizontal, flip_vertical, height, locked, move_to, numbering_type, offset, out_margins, position, remove, resize, rotation, section, set_attribute, set_out_margins, set_position, tag, width, z_order
   :undoc-members:
```

### `hwpx.model.MasterPage`

```{eval-rst}
.. autoclass:: hwpx.oxml.simple_parts.HwpxOxmlMasterPage
   :members: add_paragraph, id, page_type, paragraphs, text
   :undoc-members:
```

### `hwpx.model.Memo`

```{eval-rst}
.. autoclass:: hwpx.oxml.memo.HwpxOxmlMemo
   :members: attributes, copy_to, id, move_to, paragraphs, remove, set_attribute, set_text, text
   :undoc-members:
```

### `hwpx.model.MemoGroup`

```{eval-rst}
.. autoclass:: hwpx.oxml.memo.HwpxOxmlMemoGroup
   :members: add_memo, memos
   :undoc-members:
```

### `hwpx.model.Note`

```{eval-rst}
.. autoclass:: hwpx.oxml.memo.HwpxOxmlNote
   :members: add_hyperlink, add_paragraph, add_run, body_paragraph, copy_to, inst_id, kind, move_to, number, offset, paragraphs, remove, text
   :undoc-members:
```

### `hwpx.model.Paragraph`

```{eval-rst}
.. autoclass:: hwpx.oxml.paragraph.HwpxOxmlParagraph
   :members: add_auto_number, add_bookmark, add_chart, add_check_box, add_ellipse, add_endnote, add_equation, add_footnote, add_form_field, add_highlight, add_hyperlink, add_line, add_number_restart, add_page_hiding, add_picture, add_rectangle, add_run, add_table, alignment, available_width, bookmarks, char_pr_id_ref, clear_content, clear_layout_cache, clear_text, column_break, composed_characters, copy_range, copy_to, delete_range, endnotes, equations, first_line_indent_mm, footnotes, format_range, hyperlinks, id, indent_left_mm, indent_right_mm, insert_after, insert_before, insert_text, iter_objects, iter_paragraphs, keep_lines, keep_with_next, line_segments, line_spacing, line_texts, merge_with_next, move_after, move_before, move_range, nested_text, objects, outline_level, page_break, page_break_before, para_pr_id_ref, pictures, remove, replace_range, rubies, runs, section, set_bullet, set_numbering, shapes, spacing_after_pt, spacing_before_pt, split_at, split_run, style, style_id_ref, tables, text, widow_orphan
   :undoc-members:
```

### `hwpx.model.Picture`

```{eval-rst}
.. autoclass:: hwpx.oxml.objects.HwpxOxmlPicture
   :members: alpha, attributes, box_height, box_width, brightness, caption, contrast, copy_to, crop, description, effect, flip_horizontal, flip_vertical, glow, height, item_id, line_color, line_width_mm, locked, move_to, numbering_type, offset, original_size, out_margins, position, remove, resize, rotation, section, set_attribute, set_out_margins, set_position, shadow, tag, width, z_order
   :undoc-members:
```

### `hwpx.model.Run`

```{eval-rst}
.. autoclass:: hwpx.oxml.run.HwpxOxmlRun
   :members: bold, char_pr_id_ref, color, content, content_kinds, font, fonts, has_text_element, highlight, is_plain_text, italic, letter_spacing, ratio, remove, replace_text, set_font, set_format, size, strike, style, subscript, superscript, text, underline
   :undoc-members:
```

### `hwpx.model.Section`

```{eval-rst}
.. autoclass:: hwpx.oxml.section.HwpxOxmlSection
   :members: add_memo, add_paragraph, blocks, clear_body, clear_layout_cache, copy_paragraph_range, insert_paragraphs, memo_group, memos, paragraphs, properties, remove_paragraph, remove_paragraphs
   :undoc-members:
```

### `hwpx.model.SectionProperties`

```{eval-rst}
.. autoclass:: hwpx.oxml.section_format.HwpxOxmlSectionProperties
   :members: footer, footers, header, headers, memo_shape_id_ref, outline_shape_id_ref, page_margins, page_size, remove_footer, remove_header, remove_master_page_reference, set_footer_content, set_footer_text, set_header_content, set_header_text, set_page_margins, set_page_size, set_start_numbers, start_numbers
   :undoc-members:
```

### `hwpx.model.Shape`

```{eval-rst}
.. autoclass:: hwpx.oxml.objects.HwpxOxmlShape
   :members: attributes, box_height, box_width, caption, copy_to, description, draw_text, fill_color, flip_horizontal, flip_vertical, height, inst_id, iter_paragraphs, line_color, line_style, line_width_mm, locked, members, move_to, numbering_type, offset, out_margins, position, remove, remove_draw_text, resize, rotation, section, set_attribute, set_draw_text, set_out_margins, set_position, shape_type, ungroup, width, z_order
   :undoc-members:
```

### `hwpx.model.Table`

```{eval-rst}
.. autoclass:: hwpx.oxml.table.HwpxOxmlTable
   :members: add_cell_zone, alignment, border_fill, border_fill_id_ref, cell, cell_map, cell_spacing, cell_zones, cells_in, column_count, column_widths, columns, copy_after, copy_rows, copy_to, delete_columns, delete_rows, equalize_column_widths, equalize_row_heights, header_rows, height, in_margins, insert_columns, insert_rows, iter_grid, locked, merge_cells, move_rows, move_to, no_adjust, numbering_type, offset, out_margins, page_split, position, remove, remove_cell_zone, repeat_header, row_count, row_heights, rows, section, set_borders, set_cell_border_fill, set_cell_borders, set_cell_fill_gradient, set_cell_fill_image, set_cell_shading, set_cell_text, set_cell_zone, set_column_width, set_column_widths, set_header_rows, set_in_margins, set_out_margins, set_position, set_row_height, set_row_heights, set_shading, set_width, split_cell, split_merged_cell, text_wrap, width, z_order
   :undoc-members:
```

### `hwpx.model.TableCell`

```{eval-rst}
.. autoclass:: hwpx.oxml.table.HwpxOxmlTableCell
   :members: add_paragraph, add_table, address, address_written, border_fill, border_fill_id_ref, clear, editable, has_sub_list, height, is_header, margins, paragraphs, protected, remove, set_margins, set_size, set_span, set_text, span, tables, text, text_direction, vertical_alignment, width
   :undoc-members:
```

### `hwpx.model.TableColumn`

```{eval-rst}
.. autoclass:: hwpx.oxml.table_format.HwpxOxmlTableColumn
   :members: cells, index, width
   :undoc-members:
```

### `hwpx.model.TableRow`

```{eval-rst}
.. autoclass:: hwpx.oxml.table.HwpxOxmlTableRow
   :members: cells, height, index
   :undoc-members:
```

### `hwpx.model.Version`

```{eval-rst}
.. autoclass:: hwpx.oxml.simple_parts.HwpxOxmlVersion
```

(objects)=
## 값 객체 `hwpx.objects`

메서드가 돌려주거나 받는 값이다. `from hwpx.objects import PageSize` 로 가져온다.

### `hwpx.objects.Alignment`

```{eval-rst}
.. autoclass:: hwpx.objects.results.Alignment
   :members: LEFT, CENTER, RIGHT, JUSTIFY, DISTRIBUTE, DISTRIBUTE_SPACE
   :undoc-members:
```

### `hwpx.objects.AutoNumber`

```{eval-rst}
.. autoclass:: hwpx.objects.results.AutoNumber
   :members: kind, number, format_type, prefix, suffix, superscript, paragraph, to_dict
   :undoc-members:
```

### `hwpx.objects.BeginNumbers`

```{eval-rst}
.. autoclass:: hwpx.objects.results.BeginNumbers
   :members: page, footnote, endnote, picture, table, equation, to_dict
   :undoc-members:
```

### `hwpx.objects.BinaryItem`

```{eval-rst}
.. autoclass:: hwpx.objects.binary_item.BinaryItem
   :members: item_id, format, href, size
   :undoc-members:
```

### `hwpx.objects.Bookmark`

```{eval-rst}
.. autoclass:: hwpx.objects.form_field.Bookmark
   :members: name, kind, text, location, element, offset, remove, rename, to_dict
   :undoc-members:
```

### `hwpx.objects.BorderFillInfo`

```{eval-rst}
.. autoclass:: hwpx.objects.results.BorderFillInfo
   :members: id, left, right, top, bottom, diagonal, fill, fill_kinds, to_dict
   :undoc-members:
```

### `hwpx.objects.BorderLine`

```{eval-rst}
.. autoclass:: hwpx.objects.results.BorderLine
   :members: type, width_mm, color, to_dict
   :undoc-members:
```

### `hwpx.objects.Bullet`

```{eval-rst}
.. autoclass:: hwpx.oxml.header.Bullet
   :members: id, raw_id, char, checked_char, use_image, para_head, image, attributes, other_children, matches_id
   :undoc-members:
```

### `hwpx.objects.Button`

```{eval-rst}
.. autoclass:: hwpx.objects.checkbox.Button
   :members: caption, element, index, name, paragraph, section
   :undoc-members:
```

### `hwpx.objects.Caption`

```{eval-rst}
.. autoclass:: hwpx.oxml.objects.Caption
   :members: add_paragraph, full_size, gap, number, paragraphs, side, text, width
   :undoc-members:
```

### `hwpx.objects.CellField`

```{eval-rst}
.. autoclass:: hwpx.objects.form_field.CellField
   :members: cell, name, text, to_dict
   :undoc-members:
```

### `hwpx.objects.CellMargins`

```{eval-rst}
.. autoclass:: hwpx.objects.results.CellMargins
   :members: left, right, top, bottom, to_dict
   :undoc-members:
```

### `hwpx.objects.CellZone`

```{eval-rst}
.. autoclass:: hwpx.objects.results.CellZone
   :members: row, col, end_row, end_col, border_fill_id_ref, to_dict
   :undoc-members:
```

### `hwpx.objects.CheckBox`

```{eval-rst}
.. autoclass:: hwpx.objects.checkbox.CheckBox
   :members: caption, checked, element, index, name, offset, paragraph, section, value
   :undoc-members:
```

### `hwpx.objects.ClearBodyReport`

```{eval-rst}
.. autoclass:: hwpx.objects.results.ClearBodyReport
   :members: removed_paragraphs, removed_runs, stripped_run_children, control_content, stripped_controls, stripped_section_stories, kept_column_paragraphs, to_dict
   :undoc-members:
```

### `hwpx.objects.ColumnDefinition`

```{eval-rst}
.. autoclass:: hwpx.objects.results.ColumnDefinition
   :members: count, type, layout, same_size, gap, widths, separator, paragraph, to_dict
   :undoc-members:
```

### `hwpx.objects.ColumnLayout`

```{eval-rst}
.. autoclass:: hwpx.objects.results.ColumnLayout
   :members: count, gap_mm, to_dict
   :undoc-members:
```

### `hwpx.objects.ComboBox`

```{eval-rst}
.. autoclass:: hwpx.objects.checkbox.ComboBox
   :members: editable_text, element, index, items, name, paragraph, section, text, value
   :undoc-members:
```

### `hwpx.objects.ComposedCharacter`

```{eval-rst}
.. autoclass:: hwpx.objects.highlight.ComposedCharacter
   :members: arrangement, char_pr_id_refs, element, frame, inner_size, paragraph, remove, text, to_dict
   :undoc-members:
```

### `hwpx.objects.ContainerMember`

```{eval-rst}
.. autoclass:: hwpx.oxml.container.ContainerMember
   :members: element, x, y, text, members, ellipse, group, line, picture, polygon, rect, text_box
   :undoc-members:
```

### `hwpx.objects.CrossReference`

```{eval-rst}
.. autoclass:: hwpx.objects.form_field.CrossReference
   :members: content_type, element, hyperlink, location, offset, parameters, ref_type, remove, set_target, target, text, to_dict
   :undoc-members:
```

### `hwpx.objects.DocumentMetadata`

```{eval-rst}
.. autoclass:: hwpx.oxml.document_metadata.DocumentMetadata
   :members: title, language, creator, subject, description, keyword, lastsaveby, created_date, modified_date, date
   :undoc-members:
```

### `hwpx.objects.DocumentOptions`

```{eval-rst}
.. autoclass:: hwpx.objects.results.DocumentOptions
   :members: target_program, layout_compatibility, link_path, page_inherit, footnote_inherit, license_type, license_flag, license_lang, to_dict
   :undoc-members:
```

### `hwpx.objects.EditBox`

```{eval-rst}
.. autoclass:: hwpx.objects.checkbox.EditBox
   :members: element, index, multi_line, name, paragraph, read_only, section, text
   :undoc-members:
```

### `hwpx.objects.FieldControl`

```{eval-rst}
.. autoclass:: hwpx.objects.form_field.FieldControl
   :members: field_type, field_id, name, parameters, element, to_dict
   :undoc-members:
```

### `hwpx.objects.FieldFillResult`

```{eval-rst}
.. autoclass:: hwpx.objects.results.FieldFillResult
   :members: field, before, after, style_preserved, style_before, style_after, fit, to_dict
   :undoc-members:
```

### `hwpx.objects.FieldLocation`

```{eval-rst}
.. autoclass:: hwpx.objects.form_field.FieldLocation
   :members: section_index, paragraph_index, paragraph_index_in_section, run_index, child_index, to_dict
   :undoc-members:
```

### `hwpx.objects.FieldParameter`

```{eval-rst}
.. autoclass:: hwpx.objects.form_field.FieldParameter
   :members: name, value, to_dict
   :undoc-members:
```

### `hwpx.objects.Font`

```{eval-rst}
.. autoclass:: hwpx.oxml.header.Font
   :members: id, face, type, is_embedded, item_id, substitution, type_info, other_children
   :undoc-members:
```

### `hwpx.objects.FontReplaceReport`

```{eval-rst}
.. autoclass:: hwpx.objects.results.FontReplaceReport
   :members: src_face, dst_face, langs, repointed, declared, to_dict
   :undoc-members:
```

### `hwpx.objects.FormField`

```{eval-rst}
.. autoclass:: hwpx.objects.form_field.FormField
   :members: editable, element, end, end_location, field_id, field_type, filled, has_end, is_placeholder, location, memo, name, offset, paragraph, parameters, prompt, remove, start, text_elements, value
   :undoc-members:
```

### `hwpx.objects.FormulaField`

```{eval-rst}
.. autoclass:: hwpx.objects.form_field.FormulaField
   :members: field_id, formula, result_format, last_result, command, value, location, cell_address, parameters, element, to_dict
   :undoc-members:
```

### `hwpx.objects.GenericElement`

```{eval-rst}
.. autoclass:: hwpx.oxml.common.GenericElement
   :members: name, tag, attributes, children, text
   :undoc-members:
```

### `hwpx.objects.GridPosition`

```{eval-rst}
.. autoclass:: hwpx.oxml.table.HwpxTableGridPosition
   :members: row, column, cell, anchor, span, col_span, is_anchor, row_span
   :undoc-members:
```

### `hwpx.objects.Highlight`

```{eval-rst}
.. autoclass:: hwpx.objects.highlight.Highlight
   :members: text, color, paragraph, to_dict
   :undoc-members:
```

### `hwpx.objects.Hwp5ConversionReport`

```{eval-rst}
.. autoclass:: hwpx.hwp5.errors.Hwp5ConversionReport
   :members: unconverted, dropped, damaged, has_loss, of
   :undoc-members:
```

### `hwpx.objects.Hyperlink`

```{eval-rst}
.. autoclass:: hwpx.objects.form_field.Hyperlink
   :members: element, field_id, offset, paragraph, parameters, remove, text, to_dict, url
   :undoc-members:
```

### `hwpx.objects.InlineItem`

```{eval-rst}
.. autoclass:: hwpx.objects.results.InlineItem
   :members: kind, name, container, text, attributes, object, element, child_index, offset, attribute, to_dict
   :undoc-members:
```

### `hwpx.objects.LanguageFonts`

```{eval-rst}
.. autoclass:: hwpx.objects.results.LanguageFonts
   :members: hangul, latin, hanja, japanese, other, symbol, user, to_dict
   :undoc-members:
```

### `hwpx.objects.LineNumberShape`

```{eval-rst}
.. autoclass:: hwpx.oxml.section_format.LineNumberShape
   :members: restart_type, count_by, distance, start_number
   :undoc-members:
```

### `hwpx.objects.LineSegment`

```{eval-rst}
.. autoclass:: hwpx.objects.results.LineSegment
   :members: text_position, vertical_position, height, text_height, baseline, spacing, horizontal_position, width, flags, to_dict
   :undoc-members:
```

### `hwpx.objects.LineSpacing`

```{eval-rst}
.. autoclass:: hwpx.objects.results.LineSpacing
   :members: type, value, to_dict
   :undoc-members:
```

### `hwpx.objects.LineSpacingType`

```{eval-rst}
.. autoclass:: hwpx.objects.results.LineSpacingType
   :members: PERCENT, FIXED, BETWEEN_LINES, AT_LEAST
   :undoc-members:
```

### `hwpx.objects.ListFormatResult`

```{eval-rst}
.. autoclass:: hwpx.objects.results.ListFormatResult
   :members: formatted, paragraphs, kind, level, para_pr_id_ref, to_dict
   :undoc-members:
```

### `hwpx.objects.MemoShape`

```{eval-rst}
.. autoclass:: hwpx.oxml.header.MemoShape
   :members: id, width, line_width, line_type, line_color, fill_color, active_color, memo_type, attributes, line_width_mm, matches_id
   :undoc-members:
```

### `hwpx.objects.MisplacedDefinitions`

```{eval-rst}
.. autoclass:: hwpx.objects.results.MisplacedDefinitions
   :members: kind, ids, first, first_misplaced, sortable
   :undoc-members:
```

### `hwpx.objects.NoteShapeInfo`

```{eval-rst}
.. autoclass:: hwpx.objects.results.NoteShapeInfo
   :members: number_format, user_char, prefix, suffix, superscript, numbering, start, placement, beneath_text, separator, separator_length, between_notes, below_line, above_line, to_dict
   :undoc-members:
```

### `hwpx.objects.NumberRestart`

```{eval-rst}
.. autoclass:: hwpx.objects.results.NumberRestart
   :members: kind, number, paragraph, to_dict
   :undoc-members:
```

### `hwpx.objects.NumberingInfo`

```{eval-rst}
.. autoclass:: hwpx.objects.results.NumberingInfo
   :members: id, start, levels, level, to_dict
   :undoc-members:
```

### `hwpx.objects.NumberingLevel`

```{eval-rst}
.. autoclass:: hwpx.objects.results.NumberingLevel
   :members: level, start, number_format, text, alignment, char_pr_id_ref, auto_indent, width_adjust, text_offset, text_offset_type, checkable, use_instance_width, to_dict
   :undoc-members:
```

### `hwpx.objects.ObjectPlace`

```{eval-rst}
.. autoclass:: hwpx.objects.results.ObjectPlace
   :members: object, kind, where, section, page_type, table, row, col, owner, depth, offset, to_dict
   :undoc-members:
```

### `hwpx.objects.ObjectPosition`

```{eval-rst}
.. autoclass:: hwpx.objects.results.ObjectPosition
   :members: treat_as_char, text_wrap, text_flow, horizontal_relative_to, vertical_relative_to, horizontal_alignment, vertical_alignment, horizontal_offset, vertical_offset, flow_with_text, allow_overlap, has_position, treat_as_char_written, to_dict
   :undoc-members:
```

### `hwpx.objects.PageBorder`

```{eval-rst}
.. autoclass:: hwpx.objects.results.PageBorder
   :members: page_type, border_fill_id_ref, text_border, header_inside, footer_inside, fill_area, offset_left, offset_right, offset_top, offset_bottom, to_dict
   :undoc-members:
```

### `hwpx.objects.PageHiding`

```{eval-rst}
.. autoclass:: hwpx.objects.results.PageHiding
   :members: header, footer, master_page, border, fill, page_num, paragraph, to_dict
   :undoc-members:
```

### `hwpx.objects.PageMargins`

```{eval-rst}
.. autoclass:: hwpx.objects.results.PageMargins
   :members: left, right, top, bottom, header, footer, gutter, to_dict
   :undoc-members:
```

### `hwpx.objects.PageNumberControl`

```{eval-rst}
.. autoclass:: hwpx.objects.results.PageNumberControl
   :members: position, format_type, side_char, paragraph, to_dict
   :undoc-members:
```

### `hwpx.objects.PageSetup`

```{eval-rst}
.. autoclass:: hwpx.objects.results.PageSetup
   :members: page_size, margins, columns, units, to_dict
   :undoc-members:
```

### `hwpx.objects.PageSize`

```{eval-rst}
.. autoclass:: hwpx.objects.results.PageSize
   :members: width_mm, height_mm, orientation, to_dict
   :undoc-members:
```

### `hwpx.objects.ParagraphFormatResult`

```{eval-rst}
.. autoclass:: hwpx.objects.results.ParagraphFormatResult
   :members: formatted, paragraphs, units, to_dict
   :undoc-members:
```

### `hwpx.objects.ParagraphPlace`

```{eval-rst}
.. autoclass:: hwpx.objects.results.ParagraphPlace
   :members: paragraph, where, section, page_type, table, row, col, owner, depth, to_dict
   :undoc-members:
```

### `hwpx.objects.ParagraphProperty`

```{eval-rst}
.. autoclass:: hwpx.oxml.header.ParagraphProperty
   :members: id, raw_id, tab_pr_id_ref, condense, font_line_height, snap_to_grid, suppress_line_numbers, checked, alignment, heading, break_setting, margin, line_spacing, border, auto_spacing, version_switch, attributes, other_children, matches_id
   :undoc-members:
```

### `hwpx.objects.PictureGlow`

```{eval-rst}
.. autoclass:: hwpx.oxml.shape_position.PictureGlow
   :members: color, alpha, radius
   :undoc-members:
```

### `hwpx.objects.PictureReflection`

```{eval-rst}
.. autoclass:: hwpx.oxml.shape_position.PictureReflection
   :members: size, distance, alpha_start, alpha_end, blur
   :undoc-members:
```

### `hwpx.objects.PictureReplacement`

```{eval-rst}
.. autoclass:: hwpx.objects.results.PictureReplacement
   :members: picture, item_id, previous_item_id, removed_orphans, to_dict
   :undoc-members:
```

### `hwpx.objects.PictureShadow`

```{eval-rst}
.. autoclass:: hwpx.oxml.shape_position.PictureShadow
   :members: color, alpha, blur, direction, distance, inside
   :undoc-members:
```

### `hwpx.objects.RadioButton`

```{eval-rst}
.. autoclass:: hwpx.objects.checkbox.RadioButton
   :members: caption, checked, element, group, index, name, offset, paragraph, section, value
   :undoc-members:
```

### `hwpx.objects.Ruby`

```{eval-rst}
.. autoclass:: hwpx.objects.highlight.Ruby
   :members: alignment, element, paragraph, position, remove, ruby_text, size_ratio, text, to_dict
   :undoc-members:
```

### `hwpx.objects.RunStyle`

```{eval-rst}
.. autoclass:: hwpx.oxml.run.RunStyle
   :members: id, attributes, child_attributes, fonts, color, emboss, engrave, font, matches, outline_type, size, subscript, superscript, underline_color, underline_type
   :undoc-members:
```

### `hwpx.objects.SectionGrid`

```{eval-rst}
.. autoclass:: hwpx.oxml.section_format.SectionGrid
   :members: line_grid, char_grid, wonggoji_format
   :undoc-members:
```

### `hwpx.objects.SectionVisibility`

```{eval-rst}
.. autoclass:: hwpx.oxml.section_format.SectionVisibility
   :members: hide_first_header, hide_first_footer, hide_first_master_page, hide_first_page_num, hide_first_empty_line, show_line_number, border, fill
   :undoc-members:
```

### `hwpx.objects.StartNumbers`

```{eval-rst}
.. autoclass:: hwpx.objects.results.StartNumbers
   :members: page_starts_on, page, picture, table, equation, to_dict
   :undoc-members:
```

### `hwpx.objects.Style`

```{eval-rst}
.. autoclass:: hwpx.oxml.header.Style
   :members: id, raw_id, type, name, eng_name, para_pr_id_ref, char_pr_id_ref, next_style_id_ref, lang_id, lock_form, attributes, matches_id
   :undoc-members:
```

### `hwpx.objects.SwitchChoice`

```{eval-rst}
.. autoclass:: hwpx.objects.results.SwitchChoice
   :members: required_namespace, case, default, element, to_dict
   :undoc-members:
```

### `hwpx.objects.TabDefinition`

```{eval-rst}
.. autoclass:: hwpx.oxml.header.TabDefinition
   :members: id, raw_id, auto_tab_left, auto_tab_right, tab_stops, version_switch
   :undoc-members:
```

### `hwpx.objects.TableMapResult`

```{eval-rst}
.. autoclass:: hwpx.tools.table_navigation.TableMapResult
```

### `hwpx.objects.TableOfContents`

```{eval-rst}
.. autoclass:: hwpx.objects.form_field.TableOfContents
   :members: element, entries, hyperlink, leader, levels, lists, paragraph, rebuild, refresh_on_open, remove, styles, title, to_dict
   :undoc-members:
```

### `hwpx.objects.TableWidthCheck`

```{eval-rst}
.. autoclass:: hwpx.objects.results.TableWidthCheck
   :members: creation_width, minimum_widths, span_minimums, widths_preserved, spans_fit, fits, to_dict
   :undoc-members:
```

### `hwpx.objects.TextBlock`

```{eval-rst}
.. autoclass:: hwpx._document.text_blocks.TextBlock
   :members: id, location, paragraph, cell, in_table, text
   :undoc-members:
```

### `hwpx.objects.TextBoxField`

```{eval-rst}
.. autoclass:: hwpx.objects.form_field.TextBoxField
   :members: element, name, text, to_dict
   :undoc-members:
```

### `hwpx.objects.TextChangeReport`

```{eval-rst}
.. autoclass:: hwpx._document.text_blocks.TextChangeReport
   :members: changed, unknown_ids, unchanged, rewritten, overflow, warnings, unmeasured, ok, to_dict
   :undoc-members:
```

### `hwpx.objects.TextMatch`

```{eval-rst}
.. autoclass:: hwpx.objects.results.TextMatch
   :members: paragraph, start, end, text, groups, where, section, page_type, table, row, col, owner, depth, to_dict
   :undoc-members:
```

### `hwpx.objects.TextOutline`

```{eval-rst}
.. autoclass:: hwpx._document.text_blocks.TextOutline
   :members: to_text
   :undoc-members:
```

### `hwpx.objects.TocEntry`

```{eval-rst}
.. autoclass:: hwpx.objects.form_field.TocEntry
   :members: text, level, page, target, paragraph, to_dict
   :undoc-members:
```

### `hwpx.objects.TrackChange`

```{eval-rst}
.. autoclass:: hwpx.oxml.header.TrackChange
   :members: id, raw_id, change_type, date, author_id, char_shape_id, para_shape_id, hide, attributes, matches_id
   :undoc-members:
```

### `hwpx.objects.TrackChangeAuthor`

```{eval-rst}
.. autoclass:: hwpx.oxml.header.TrackChangeAuthor
   :members: id, raw_id, name, mark, color, attributes, matches_id
   :undoc-members:
```

### `hwpx.objects.TrackedChange`

```{eval-rst}
.. autoclass:: hwpx.objects.tracked.TrackedChange
   :members: change_id, kind, author, date, paragraph, to_dict
   :undoc-members:
```

### `hwpx.objects.TrackedReplacement`

```{eval-rst}
.. autoclass:: hwpx.objects.tracked.TrackedReplacement
   :members: delete, insert, to_dict
   :undoc-members:
```

### `hwpx.objects.Units`

```{eval-rst}
.. autoclass:: hwpx.objects.results.Units
   :members: indent, paragraph_spacing, line_spacing, page, margins, columns_gap, to_dict
   :undoc-members:
```

### `hwpx.objects.ValidationReport`

```{eval-rst}
.. autoclass:: hwpx.tools.validator.ValidationReport
   :members: validated_parts, issues, errors, ok, warnings
   :undoc-members:
```

(modules)=
## 하위 모듈

모듈 경로로 가져오는 이름 가운데 약속인 것이다.

### 모듈 `hwpx.tools.exporter`

#### `hwpx.tools.exporter.ListLabels`

```{eval-rst}
.. autoclass:: hwpx.tools.exporter.ListLabels
   :members: kind, label
   :special-members: __init__
   :undoc-members:
```

#### `hwpx.tools.exporter.NUMBER_TEXT_FORMATS`

상수 (`frozenset`).

#### `hwpx.tools.exporter.NoteLabels`

```{eval-rst}
.. autoclass:: hwpx.tools.exporter.NoteLabels
   :members: label
   :special-members: __init__
   :undoc-members:
```

#### `hwpx.tools.exporter.number_text`

```{eval-rst}
.. autofunction:: hwpx.tools.exporter.number_text
```

#### `hwpx.tools.exporter.table_grid_text`

```{eval-rst}
.. autofunction:: hwpx.tools.exporter.table_grid_text
```

### 모듈 `hwpx.oxml.run`

#### `hwpx.oxml.run.HwpxOxmlRun`

`hwpx.model.Run` 와 같은 객체다. 설명은 그 이름에 있다.

#### `hwpx.oxml.run.text_element_content`

```{eval-rst}
.. autofunction:: hwpx.oxml.run.text_element_content
```

### 모듈 `hwpx.oxml.paragraph_heading`

#### `hwpx.oxml.paragraph_heading.heading_outline_level`

```{eval-rst}
.. autofunction:: hwpx.oxml.paragraph_heading.heading_outline_level
```

#### `hwpx.oxml.paragraph_heading.outline_style_level`

```{eval-rst}
.. autofunction:: hwpx.oxml.paragraph_heading.outline_style_level
```

#### `hwpx.oxml.paragraph_heading.paragraph_heading`

```{eval-rst}
.. autofunction:: hwpx.oxml.paragraph_heading.paragraph_heading
```

### 모듈 `hwpx.oxml.hyperlink_form`

#### `hwpx.oxml.hyperlink_form.hyperlink_target`

```{eval-rst}
.. autofunction:: hwpx.oxml.hyperlink_form.hyperlink_target
```

### 모듈 `hwpx.oxml.table_sizes`

#### `hwpx.oxml.table_sizes.cell_margins_of`

```{eval-rst}
.. autofunction:: hwpx.oxml.table_sizes.cell_margins_of
```

### 모듈 `hwpx.oxml.section_format`

#### `hwpx.oxml.section_format.PAGE_LANDSCAPE`

상수 (`str`).

#### `hwpx.oxml.section_format.PAGE_PORTRAIT`

상수 (`str`).

### 모듈 `hwpx.oxml.utils`

#### `hwpx.oxml.utils.LINE_WIDTHS_MM`

상수 (`tuple`).

### 모듈 `hwpx.oxml.shape_position`

#### `hwpx.oxml.shape_position.LINE_WIDTH_UNITS_PER_MM`

상수 (`int`).

#### `hwpx.oxml.shape_position.line_width_mm_for_units`

```{eval-rst}
.. autofunction:: hwpx.oxml.shape_position.line_width_mm_for_units
```

#### `hwpx.oxml.shape_position.line_width_units`

```{eval-rst}
.. autofunction:: hwpx.oxml.shape_position.line_width_units
```

### 모듈 `hwpx.oxml.namespaces`

#### `hwpx.oxml.namespaces.HC`

상수 (`str`).

#### `hwpx.oxml.namespaces.HH`

상수 (`str`).

#### `hwpx.oxml.namespaces.HP`

상수 (`str`).

#### `hwpx.oxml.namespaces.HS`

상수 (`str`).

#### `hwpx.oxml.namespaces.OPF_NS`

상수 (`str`).

#### `hwpx.oxml.namespaces.qn`

```{eval-rst}
.. autofunction:: hwpx.oxml.namespaces.qn
```

#### `hwpx.oxml.namespaces.tag_local_name`

```{eval-rst}
.. autofunction:: hwpx.oxml.namespaces.tag_local_name
```

### 모듈 `hwpx.opc.security`

#### `hwpx.opc.security.ArchiveReader`

```{eval-rst}
.. autoclass:: hwpx.opc.security.ArchiveReader
   :members: bytes_read, close, info, infos, limits, names, read, read_all, verify, zipfile
   :special-members: __init__
   :undoc-members:
```

#### `hwpx.opc.security.HwpxSecurityError`

```{eval-rst}
.. autoclass:: hwpx.opc.security.HwpxSecurityError
   :members: default_code, to_dict
   :special-members: __init__
   :undoc-members:
```

#### `hwpx.opc.security.MAX_XML_BYTES`

상수 (`int`).

#### `hwpx.opc.security.MAX_XML_DEPTH`

상수 (`int`).

#### `hwpx.opc.security.MAX_ZIP_COMPRESSION_RATIO`

상수 (`float`).

#### `hwpx.opc.security.MAX_ZIP_ENTRIES`

상수 (`int`).

#### `hwpx.opc.security.MAX_ZIP_MEMBER_BYTES`

상수 (`int`).

#### `hwpx.opc.security.MAX_ZIP_MIMETYPE_BYTES`

상수 (`int`).

#### `hwpx.opc.security.MAX_ZIP_SMALL_PART_BYTES`

상수 (`int`).

#### `hwpx.opc.security.MAX_ZIP_TOTAL_UNCOMPRESSED_BYTES`

상수 (`int`).

#### `hwpx.opc.security.ZipGuardLimits`

```{eval-rst}
.. autoclass:: hwpx.opc.security.ZipGuardLimits
   :members: max_entries, max_member_bytes, max_total_uncompressed_bytes, max_compression_ratio
   :undoc-members:
```

#### `hwpx.opc.security.guard_xml_bytes`

```{eval-rst}
.. autofunction:: hwpx.opc.security.guard_xml_bytes
```

#### `hwpx.opc.security.guard_xml_depth`

```{eval-rst}
.. autofunction:: hwpx.opc.security.guard_xml_depth
```

#### `hwpx.opc.security.guard_zip_file`

```{eval-rst}
.. autofunction:: hwpx.opc.security.guard_zip_file
```

#### `hwpx.opc.security.parse_xml_stdlib`

```{eval-rst}
.. autofunction:: hwpx.opc.security.parse_xml_stdlib
```

#### `hwpx.opc.security.read_member`

```{eval-rst}
.. autofunction:: hwpx.opc.security.read_member
```

#### `hwpx.opc.security.read_zip_members`

```{eval-rst}
.. autofunction:: hwpx.opc.security.read_zip_members
```

### 모듈 `hwpx.form_fit`

#### `hwpx.form_fit.FitEngine`

```{eval-rst}
.. autoclass:: hwpx.form_fit.engine.FitEngine
   :members: fit
   :undoc-members:
```

#### `hwpx.form_fit.FitPolicy`

```{eval-rst}
.. autoclass:: hwpx.form_fit.policy.FitPolicy
   :members: mode, max_lines, min_font_pt, max_font_pt, allow_row_expand, overflow, effective_max_lines, keep, may_shrink, may_wrap, with_
   :undoc-members:
```

#### `hwpx.form_fit.FitResult`

```{eval-rst}
.. autoclass:: hwpx.form_fit.report.FitResult
   :members: ok, value, applied_value, applied_style_changes, lines, font_pt, overflow_detected, truncated, confidence, warnings, errors, field_id, style_changed, suggested_retry, to_dict
   :undoc-members:
```

#### `hwpx.form_fit.SlotMetrics`

```{eval-rst}
.. autoclass:: hwpx.form_fit.measure.SlotMetrics
   :members: available_width, font_pt, max_lines, raw_width, source, available_height, line_spacing_ratio, inline_object_width, inline_object_count, height_unavailable, text_style, line_width, min_line_width, line_spacing, font_line, vertical_text, capacity, height_lines, height_lines_optimistic, line_height, line_size
   :undoc-members:
```

#### `hwpx.form_fit.TextStyle`

```{eval-rst}
.. autoclass:: hwpx.form_fit.measure.TextStyle
   :members: ratio, spacing, use_font_space, break_latin_word, break_non_latin_word, condense, indent, margin_left, margin_right, space_before, hangul_advance, glyph_face, hangul_face, latin_face, symbol_face, scripts, head, head_hangs, tab_stop, tab_stops, auto_tab_left, auto_tab_right, bold, italic, auto_space_latin, auto_space_digit, script_size, script_sizes, line_wrap
   :undoc-members:
```

#### `hwpx.form_fit.char_advance`

```{eval-rst}
.. autofunction:: hwpx.form_fit.measure.char_advance
```

#### `hwpx.form_fit.estimate_text_width`

```{eval-rst}
.. autofunction:: hwpx.form_fit.measure.estimate_text_width
```

#### `hwpx.form_fit.indented_widths`

```{eval-rst}
.. autofunction:: hwpx.form_fit.measure.indented_widths
```

#### `hwpx.form_fit.resolve_slot_metrics`

```{eval-rst}
.. autofunction:: hwpx.form_fit.measure.resolve_slot_metrics
```

#### `hwpx.form_fit.text_style_from_refs`

```{eval-rst}
.. autofunction:: hwpx.form_fit.measure.text_style_from_refs
```

### 모듈 `hwpx.equation`

#### `hwpx.equation.EQEDIT_MATHML_OPERATOR_COMMANDS`

상수 (`frozenset`).

#### `hwpx.equation.EquationConversionError`

```{eval-rst}
.. autoclass:: hwpx.equation.eqedit.EquationConversionError
   :members: default_code, to_dict
   :special-members: __init__
   :undoc-members:
```

#### `hwpx.equation.UnsupportedLatexError`

```{eval-rst}
.. autoclass:: hwpx.equation.authoring.UnsupportedLatexError
   :members: default_code, to_dict
   :special-members: __init__
   :undoc-members:
```

#### `hwpx.equation.eqedit_to_latex`

```{eval-rst}
.. autofunction:: hwpx.equation.eqedit.eqedit_to_latex
```

#### `hwpx.equation.estimate_equation_size`

```{eval-rst}
.. autofunction:: hwpx.equation.authoring.estimate_equation_size
```

#### `hwpx.equation.latex_to_eqedit`

```{eval-rst}
.. autofunction:: hwpx.equation.authoring.latex_to_eqedit
```

### 모듈 `hwpx.errors`

#### `hwpx.errors.ERROR_CODES`

상수 (`dict`).

#### `hwpx.errors.ERROR_CODE_DOMAINS`

상수 (`frozenset`).

#### `hwpx.errors.GRANDFATHERED_CODES`

상수 (`frozenset`).

#### `hwpx.errors.Hwp5ConversionWarning`

```{eval-rst}
.. autoclass:: hwpx.errors.Hwp5ConversionWarning
```

#### `hwpx.errors.Hwp5Error`

```{eval-rst}
.. autoclass:: hwpx.errors.Hwp5Error
   :members: default_code, to_dict
   :special-members: __init__
   :undoc-members:
```

#### `hwpx.errors.HwpxAttributeError`

```{eval-rst}
.. autoclass:: hwpx.errors.HwpxAttributeError
   :members: default_code, to_dict
   :special-members: __init__
   :undoc-members:
```

#### `hwpx.errors.HwpxEncryptionError`

```{eval-rst}
.. autoclass:: hwpx.errors.HwpxEncryptionError
   :members: default_code, to_dict
   :special-members: __init__
   :undoc-members:
```

#### `hwpx.errors.HwpxError`

```{eval-rst}
.. autoclass:: hwpx.errors.HwpxError
   :members: default_code, to_dict
   :special-members: __init__
   :undoc-members:
```

#### `hwpx.errors.HwpxIndexError`

```{eval-rst}
.. autoclass:: hwpx.errors.HwpxIndexError
   :members: default_code, to_dict
   :special-members: __init__
   :undoc-members:
```

#### `hwpx.errors.HwpxLookupError`

```{eval-rst}
.. autoclass:: hwpx.errors.HwpxLookupError
   :members: default_code, to_dict
   :special-members: __init__
   :undoc-members:
```

#### `hwpx.errors.HwpxStateError`

```{eval-rst}
.. autoclass:: hwpx.errors.HwpxStateError
   :members: default_code, to_dict
   :special-members: __init__
   :undoc-members:
```

#### `hwpx.errors.HwpxTypeError`

```{eval-rst}
.. autoclass:: hwpx.errors.HwpxTypeError
   :members: default_code, to_dict
   :special-members: __init__
   :undoc-members:
```

#### `hwpx.errors.HwpxValueError`

```{eval-rst}
.. autoclass:: hwpx.errors.HwpxValueError
   :members: default_code, to_dict
   :special-members: __init__
   :undoc-members:
```

#### `hwpx.errors.RENAMED_CODES`

상수 (`dict`).

#### `hwpx.errors.ReplaceScopeWarning`

```{eval-rst}
.. autoclass:: hwpx.errors.ReplaceScopeWarning
```

#### `hwpx.errors.SaveError`

```{eval-rst}
.. autoclass:: hwpx.errors.SaveError
   :members: default_code, report, to_dict
   :special-members: __init__
   :undoc-members:
```

#### `hwpx.errors.SaveTargetError`

```{eval-rst}
.. autoclass:: hwpx.errors.SaveTargetError
   :members: default_code, to_dict
   :special-members: __init__
   :undoc-members:
```

#### `hwpx.errors.UnknownNameWarning`

```{eval-rst}
.. autoclass:: hwpx.errors.UnknownNameWarning
```

### 모듈 `hwpx.write_only`

#### `hwpx.write_only.WriteOnlyCell`

```{eval-rst}
.. autoclass:: hwpx.write_only.WriteOnlyCell
   :members: text, char_pr_id_ref, para_pr_id_ref, border_fill_id_ref, col_span, row_span, vertical_alignment
   :undoc-members:
```

#### `hwpx.write_only.WriteOnlyDocument`

```{eval-rst}
.. autoclass:: hwpx.write_only.WriteOnlyDocument
   :members: add_heading, add_paragraph, add_table, base, save, to_bytes
   :special-members: __init__
   :undoc-members:
```

### 모듈 `hwpx.body_patch`

#### `hwpx.body_patch.apply_body_ops`

```{eval-rst}
.. autofunction:: hwpx.body_patch.apply_body_ops
```

#### `hwpx.body_patch.direct_paragraph_spans`

```{eval-rst}
.. autofunction:: hwpx.body_patch.direct_paragraph_spans
```

#### `hwpx.body_patch.recolor_runs_by_color`

```{eval-rst}
.. autofunction:: hwpx.body_patch.recolor_runs_by_color
```

#### `hwpx.body_patch.strip_runs_by_color`

```{eval-rst}
.. autofunction:: hwpx.body_patch.strip_runs_by_color
```

### 모듈 `hwpx.capabilities`

#### `hwpx.capabilities.contract_document`

```{eval-rst}
.. autofunction:: hwpx.capabilities.contract_document
```

#### `hwpx.capabilities.contract_json_schema`

```{eval-rst}
.. autofunction:: hwpx.capabilities.contract_json_schema
```

#### `hwpx.capabilities.find_names`

```{eval-rst}
.. autofunction:: hwpx.capabilities.find_names
```

#### `hwpx.capabilities.task_example`

```{eval-rst}
.. autofunction:: hwpx.capabilities.task_example
```

#### `hwpx.capabilities.task_examples`

```{eval-rst}
.. autofunction:: hwpx.capabilities.task_examples
```

### 모듈 `hwpx.form_fit.apply`

#### `hwpx.form_fit.apply.fit_cell_text`

```{eval-rst}
.. autofunction:: hwpx.form_fit.apply.fit_cell_text
```

### 모듈 `hwpx.form_fit.measure`

#### `hwpx.form_fit.measure.Confidence`

```{eval-rst}
.. autofunction:: typing.Literal
```

#### `hwpx.form_fit.measure.DEFAULT_LINE_SPACING_RATIO`

상수 (`float`).

#### `hwpx.form_fit.measure.DEFAULT_SAFETY`

상수 (`float`).

#### `hwpx.form_fit.measure.GROSS_ROW_GROWTH_FACTOR`

상수 (`float`).

#### `hwpx.form_fit.measure.MIN_LINE_SPACING_RATIO`

상수 (`float`).

#### `hwpx.form_fit.measure.MIN_ROW_GROWTH_LINES`

상수 (`int`).

#### `hwpx.form_fit.measure.Measurement`

```{eval-rst}
.. autoclass:: hwpx.form_fit.measure.Measurement
   :members: width, lines, fits, confidence, ratio, band, notes, overflow, to_dict
   :undoc-members:
```

#### `hwpx.form_fit.measure.SlotMetrics`

`hwpx.form_fit.SlotMetrics` 와 같은 객체다. 설명은 그 이름에 있다.

#### `hwpx.form_fit.measure.char_advance`

`hwpx.form_fit.char_advance` 와 같은 객체다. 설명은 그 이름에 있다.

#### `hwpx.form_fit.measure.classify_char`

```{eval-rst}
.. autofunction:: hwpx.form_fit.measure.classify_char
```

#### `hwpx.form_fit.measure.estimate_lines`

```{eval-rst}
.. autofunction:: hwpx.form_fit.measure.estimate_lines
```

#### `hwpx.form_fit.measure.estimate_text_width`

`hwpx.form_fit.estimate_text_width` 와 같은 객체다. 설명은 그 이름에 있다.

#### `hwpx.form_fit.measure.glyph_advance_em`

```{eval-rst}
.. autofunction:: hwpx.form_fit.measure.glyph_advance_em
```

#### `hwpx.form_fit.measure.measure`

```{eval-rst}
.. autofunction:: hwpx.form_fit.measure.measure
```

#### `hwpx.form_fit.measure.resolve_slot_metrics`

`hwpx.form_fit.resolve_slot_metrics` 와 같은 객체다. 설명은 그 이름에 있다.

### 모듈 `hwpx.form_fit.policy`

#### `hwpx.form_fit.policy.FitMode`

```{eval-rst}
.. autofunction:: typing.Literal
```

#### `hwpx.form_fit.policy.FitPolicy`

`hwpx.form_fit.FitPolicy` 와 같은 객체다. 설명은 그 이름에 있다.

#### `hwpx.form_fit.policy.OverflowAction`

```{eval-rst}
.. autofunction:: typing.Literal
```

### 모듈 `hwpx.form_fit.report`

#### `hwpx.form_fit.report.FIELD_OVERFLOW`

상수 (`str`).

#### `hwpx.form_fit.report.FitResult`

`hwpx.form_fit.FitResult` 와 같은 객체다. 설명은 그 이름에 있다.

#### `hwpx.form_fit.report.to_form_report`

```{eval-rst}
.. autofunction:: hwpx.form_fit.report.to_form_report
```

### 모듈 `hwpx.layout`

#### `hwpx.layout.lint_layout`

```{eval-rst}
.. autofunction:: hwpx.layout.lint.lint_layout
```

### 모듈 `hwpx.mutation_report`

#### `hwpx.mutation_report.ChangedPart`

```{eval-rst}
.. autoclass:: hwpx.mutation_report.ChangedPart
   :members: path, reason, ranges, to_dict
   :undoc-members:
```

#### `hwpx.mutation_report.MutationReport`

`hwpx.MutationReport` 와 같은 객체다. 설명은 그 이름에 있다.

#### `hwpx.mutation_report.PreservationCounts`

```{eval-rst}
.. autoclass:: hwpx.mutation_report.PreservationCounts
   :members: verified, changed, to_dict
   :undoc-members:
```

#### `hwpx.mutation_report.PreservationSummary`

```{eval-rst}
.. autoclass:: hwpx.mutation_report.PreservationSummary
   :members: untouched_part_payloads, untouched_local_zip_records, whole_package_identical, zip_records_rewritten, output_read_back, to_dict
   :undoc-members:
```

#### `hwpx.mutation_report.member_diff_bytes`

```{eval-rst}
.. autofunction:: hwpx.mutation_report.member_diff_bytes
```

#### `hwpx.mutation_report.verification_from_open_safety`

```{eval-rst}
.. autofunction:: hwpx.mutation_report.verification_from_open_safety
```

#### `hwpx.mutation_report.visual_value_from_status`

```{eval-rst}
.. autofunction:: hwpx.mutation_report.visual_value_from_status
```

### 모듈 `hwpx.oxml.objects`

#### `hwpx.oxml.objects.wrap_object`

```{eval-rst}
.. autofunction:: hwpx.oxml.objects.wrap_object
```

### 모듈 `hwpx.patch`

#### `hwpx.patch.paragraph_chunks`

```{eval-rst}
.. autofunction:: hwpx.patch.paragraph_chunks
```

#### `hwpx.patch.paragraph_patch`

`hwpx.paragraph_patch` 와 같은 객체다. 설명은 그 이름에 있다.

#### `hwpx.patch.rewrite_package_parts`

```{eval-rst}
.. autofunction:: hwpx.patch.rewrite_package_parts
```

### 모듈 `hwpx.plan`

#### `hwpx.plan.PlanValidationError`

```{eval-rst}
.. autoclass:: hwpx.plan._model.PlanValidationError
   :members: default_code, to_dict
   :special-members: __init__
   :undoc-members:
```

#### `hwpx.plan.apply_edit_plan`

```{eval-rst}
.. autofunction:: hwpx.plan._execute.apply_edit_plan
```

### 모듈 `hwpx.quality.rendering`

#### `hwpx.quality.rendering.EditMask`

```{eval-rst}
.. autoclass:: hwpx.quality.rendering.EditMask
   :members: regions, is_empty, rects_for, single
   :undoc-members:
```

#### `hwpx.quality.rendering.RenderBackend`

```{eval-rst}
.. autoclass:: hwpx.quality.rendering.RenderBackend
   :members: available, check
   :special-members: __init__
   :undoc-members:
```

#### `hwpx.quality.rendering.VisualReport`

```{eval-rst}
.. autoclass:: hwpx.quality.rendering.VisualReport
   :members: ok, render_checked, original_render, output_render, diff_image, unexpected_diff_outside_mask, overlap_detected, overflow_detected, table_break_detected, page_count_changed, warnings, errors, max_diff_ratio, before_page_count, after_page_count, to_dict
   :undoc-members:
```

### 모듈 `hwpx.table_patch`

#### `hwpx.table_patch.ResolvedCellTarget`

```{eval-rst}
.. autoclass:: hwpx.table_patch.ResolvedCellTarget
   :members: section_path, table_index, logical_row, logical_col, row, col, to_dict
   :undoc-members:
```

#### `hwpx.table_patch.apply_table_ops`

```{eval-rst}
.. autofunction:: hwpx.table_patch.apply_table_ops
```

#### `hwpx.table_patch.build_grid`

```{eval-rst}
.. autofunction:: hwpx.table_patch.build_grid
```

#### `hwpx.table_patch.cell_paragraph_spans`

```{eval-rst}
.. autofunction:: hwpx.table_patch.cell_paragraph_spans
```

#### `hwpx.table_patch.direct_table_cells`

```{eval-rst}
.. autofunction:: hwpx.table_patch.direct_table_cells
```

#### `hwpx.table_patch.fill_cells`

```{eval-rst}
.. autofunction:: hwpx.table_patch.fill_cells
```

#### `hwpx.table_patch.iter_table_spans`

```{eval-rst}
.. autofunction:: hwpx.table_patch.iter_table_spans
```

#### `hwpx.table_patch.read_source_bytes`

```{eval-rst}
.. autofunction:: hwpx.table_patch.read_source_bytes
```

#### `hwpx.table_patch.resolve_cell_target`

```{eval-rst}
.. autofunction:: hwpx.table_patch.resolve_cell_target
```

#### `hwpx.table_patch.section_parts`

```{eval-rst}
.. autofunction:: hwpx.table_patch.section_parts
```

#### `hwpx.table_patch.strip_trailing_table_captions`

```{eval-rst}
.. autofunction:: hwpx.table_patch.strip_trailing_table_captions
```

#### `hwpx.table_patch.table_summary`

```{eval-rst}
.. autofunction:: hwpx.table_patch.table_summary
```

#### `hwpx.table_patch.table_text`

```{eval-rst}
.. autofunction:: hwpx.table_patch.table_text
```

#### `hwpx.table_patch.verify_fill`

```{eval-rst}
.. autofunction:: hwpx.table_patch.verify_fill
```

### 모듈 `hwpx.templates`

#### `hwpx.templates.blank_document_bytes`

```{eval-rst}
.. autofunction:: hwpx.templates.blank_document_bytes
```

### 모듈 `hwpx.tools.id_integrity`

#### `hwpx.tools.id_integrity.IdIntegrityReport`

```{eval-rst}
.. autoclass:: hwpx.tools.id_integrity.IdIntegrityReport
   :members: dangling, ignored, orphan_bin_data, ok
   :undoc-members:
```

#### `hwpx.tools.id_integrity.check_id_integrity`

```{eval-rst}
.. autofunction:: hwpx.tools.id_integrity.check_id_integrity
```

### 모듈 `hwpx.tools.idempotence`

#### `hwpx.tools.idempotence.IdempotenceReport`

```{eval-rst}
.. autoclass:: hwpx.tools.idempotence.IdempotenceReport
   :members: ok, changed_parts, added_parts, removed_parts, summary, to_dict
   :undoc-members:
```

#### `hwpx.tools.idempotence.check_idempotent_pair`

```{eval-rst}
.. autofunction:: hwpx.tools.idempotence.check_idempotent_pair
```

### 모듈 `hwpx.tools.package_reconcile`

#### `hwpx.tools.package_reconcile.PackageReconcileReport`

```{eval-rst}
.. autoclass:: hwpx.tools.package_reconcile.PackageReconcileReport
   :members: ok, expected_sections, produced_sections, problems, summary, to_dict
   :undoc-members:
```

#### `hwpx.tools.package_reconcile.reconcile_package_with_document`

```{eval-rst}
.. autofunction:: hwpx.tools.package_reconcile.reconcile_package_with_document
```

### 모듈 `hwpx.tools.package_validator`

#### `hwpx.tools.package_validator.EditorOpenSafetyReport`

`hwpx.EditorOpenSafetyReport` 와 같은 객체다. 설명은 그 이름에 있다.

#### `hwpx.tools.package_validator.PackageValidationReport`

`hwpx.PackageValidationReport` 와 같은 객체다. 설명은 그 이름에 있다.

#### `hwpx.tools.package_validator.is_editor_open_blocking_issue`

```{eval-rst}
.. autofunction:: hwpx.tools.package_validator.is_editor_open_blocking_issue
```

#### `hwpx.tools.package_validator.validate_editor_open_safety`

`hwpx.validate_editor_open_safety` 와 같은 객체다. 설명은 그 이름에 있다.

#### `hwpx.tools.package_validator.validate_package`

`hwpx.validate_package` 와 같은 객체다. 설명은 그 이름에 있다.

### 모듈 `hwpx.tools.page_guard`

#### `hwpx.tools.page_guard.DocumentMetrics`

```{eval-rst}
.. autoclass:: hwpx.tools.page_guard.DocumentMetrics
   :members: section_count, paragraph_count, page_break_count, column_break_count, table_count, shape_count, control_count, table_shapes, shape_types, control_types, text_char_total, text_char_total_nospace, paragraph_text_lengths
   :undoc-members:
```

#### `hwpx.tools.page_guard.collect_metrics`

```{eval-rst}
.. autofunction:: hwpx.tools.page_guard.collect_metrics
```

#### `hwpx.tools.page_guard.compare_metrics`

```{eval-rst}
.. autofunction:: hwpx.tools.page_guard.compare_metrics
```

#### `hwpx.tools.page_guard.main`

```{eval-rst}
.. autofunction:: hwpx.tools.page_guard.main
```

### 모듈 `hwpx.tools.read_fidelity`

#### `hwpx.tools.read_fidelity.collect_notes`

```{eval-rst}
.. autofunction:: hwpx.tools.read_fidelity.collect_notes
```

#### `hwpx.tools.read_fidelity.fontface_maps`

```{eval-rst}
.. autofunction:: hwpx.tools.read_fidelity.fontface_maps
```

#### `hwpx.tools.read_fidelity.run_span`

```{eval-rst}
.. autofunction:: hwpx.tools.read_fidelity.run_span
```

### 모듈 `hwpx.tools.redline`

#### `hwpx.tools.redline.REDLINE_VERIFY_REPORT_VERSION`

상수 (`str`).

#### `hwpx.tools.redline.verify_redline`

```{eval-rst}
.. autofunction:: hwpx.tools.redline.verify_redline
```

### 모듈 `hwpx.tools.repair`

#### `hwpx.tools.repair.repair_from_recovered`

```{eval-rst}
.. autofunction:: hwpx.tools.repair.repair_from_recovered
```

#### `hwpx.tools.repair.repair_repack`

```{eval-rst}
.. autofunction:: hwpx.tools.repair.repair_repack
```

### 모듈 `hwpx.tools.template_analyzer`

#### `hwpx.tools.template_analyzer.CellSummary`

```{eval-rst}
.. autoclass:: hwpx.tools.template_analyzer.CellSummary
   :members: row, col, row_span, col_span, width, height, margin, vert_align, char_pr_id_refs, runs, text
   :undoc-members:
```

#### `hwpx.tools.template_analyzer.CharPropertySummary`

```{eval-rst}
.. autoclass:: hwpx.tools.template_analyzer.CharPropertySummary
   :members: id, attributes, flags, font_ref, human_readable
   :undoc-members:
```

#### `hwpx.tools.template_analyzer.ColumnWidthSummary`

```{eval-rst}
.. autoclass:: hwpx.tools.template_analyzer.ColumnWidthSummary
   :members: widths, complete, source_cell_count, skipped_colspan_cell_count
   :undoc-members:
```

#### `hwpx.tools.template_analyzer.FontFaceSummary`

```{eval-rst}
.. autoclass:: hwpx.tools.template_analyzer.FontFaceSummary
   :members: lang, fonts
   :undoc-members:
```

#### `hwpx.tools.template_analyzer.HeaderSummary`

```{eval-rst}
.. autoclass:: hwpx.tools.template_analyzer.HeaderSummary
   :members: font_count, char_pr_count, para_pr_count, border_fill_count
   :undoc-members:
```

#### `hwpx.tools.template_analyzer.RunStyleReference`

```{eval-rst}
.. autoclass:: hwpx.tools.template_analyzer.RunStyleReference
   :members: section_path, run_index, char_pr_id_ref, text, style
   :undoc-members:
```

#### `hwpx.tools.template_analyzer.SectionLayoutSummary`

```{eval-rst}
.. autoclass:: hwpx.tools.template_analyzer.SectionLayoutSummary
   :members: section_path, page_width, page_height, margins, computed_body_width
   :undoc-members:
```

#### `hwpx.tools.template_analyzer.TEMPLATE_ANALYSIS_SCHEMA_VERSION`

상수 (`str`).

#### `hwpx.tools.template_analyzer.TableSummary`

```{eval-rst}
.. autoclass:: hwpx.tools.template_analyzer.TableSummary
   :members: section_path, table_index, row_count, column_count, column_widths, cells
   :undoc-members:
```

#### `hwpx.tools.template_analyzer.TemplateAnalysis`

```{eval-rst}
.. autoclass:: hwpx.tools.template_analyzer.TemplateAnalysis
   :members: schema_version, source_name, part_names, rootfiles, manifest_path, manifest_item_paths, header_paths, section_paths, master_page_paths, history_paths, bin_data_paths, version_path, header_summary, font_faces, char_properties, section_layouts, table_summaries, run_style_references, proxy_metrics
   :undoc-members:
```

#### `hwpx.tools.template_analyzer.analyze_template`

```{eval-rst}
.. autofunction:: hwpx.tools.template_analyzer.analyze_template
```

#### `hwpx.tools.template_analyzer.extract_template_parts`

```{eval-rst}
.. autofunction:: hwpx.tools.template_analyzer.extract_template_parts
```

#### `hwpx.tools.template_analyzer.main`

```{eval-rst}
.. autofunction:: hwpx.tools.template_analyzer.main
```

### 모듈 `hwpx.tools.text_extractor`

#### `hwpx.tools.text_extractor.AnnotationOptions`

```{eval-rst}
.. autoclass:: hwpx.tools.text_extractor.AnnotationOptions
   :members: highlight, highlight_start, highlight_end, highlight_summary, footnote, endnote, note_inline_format, note_placeholder, note_summary, note_joiner, hyperlink, hyperlink_target_format, hyperlink_placeholder, hyperlink_summary, control, control_placeholder, control_summary, control_joiner
   :undoc-members:
```

#### `hwpx.tools.text_extractor.TextExtractor`

`hwpx.TextExtractor` 와 같은 객체다. 설명은 그 이름에 있다.

### 모듈 `hwpx.tools.toc_author`

#### `hwpx.tools.toc_author.add_native_toc`

```{eval-rst}
.. autofunction:: hwpx.tools.toc_author.add_native_toc
```

#### `hwpx.tools.toc_author.add_page_crossref`

```{eval-rst}
.. autofunction:: hwpx.tools.toc_author.add_page_crossref
```

#### `hwpx.tools.toc_author.ensure_body_styles_not_collected`

```{eval-rst}
.. autofunction:: hwpx.tools.toc_author.ensure_body_styles_not_collected
```

### 모듈 `hwpx.tools.toc_fidelity`

#### `hwpx.tools.toc_fidelity.structural_report`

```{eval-rst}
.. autofunction:: hwpx.tools.toc_fidelity.structural_report
```

#### `hwpx.tools.toc_fidelity.toc_verify`

```{eval-rst}
.. autofunction:: hwpx.tools.toc_fidelity.toc_verify
```

### 모듈 `hwpx.tools.validator`

#### `hwpx.tools.validator.ValidationReport`

`hwpx.objects.ValidationReport` 와 같은 객체다. 설명은 그 이름에 있다.

#### `hwpx.tools.validator.validate_document`

```{eval-rst}
.. autofunction:: hwpx.tools.validator.validate_document
```

### 모듈 `hwpx.document`

#### `hwpx.document.HwpxDocument`

`hwpx.HwpxDocument` 와 같은 객체다. 설명은 그 이름에 있다.

### 모듈 `hwpx.form_fit.engine`

#### `hwpx.form_fit.engine.FitEngine`

`hwpx.form_fit.FitEngine` 와 같은 객체다. 설명은 그 이름에 있다.

### 모듈 `hwpx.opc.package`

#### `hwpx.opc.package.HwpxPackage`

`hwpx.HwpxPackage` 와 같은 객체다. 설명은 그 이름에 있다.

### 모듈 `hwpx.oxml`

#### `hwpx.oxml.HwpxOxmlParagraph`

`hwpx.model.Paragraph` 와 같은 객체다. 설명은 그 이름에 있다.

#### `hwpx.oxml.HwpxOxmlShape`

`hwpx.model.Shape` 와 같은 객체다. 설명은 그 이름에 있다.

#### `hwpx.oxml.HwpxOxmlTableCell`

`hwpx.model.TableCell` 와 같은 객체다. 설명은 그 이름에 있다.

#### `hwpx.oxml.Style`

`hwpx.objects.Style` 와 같은 객체다. 설명은 그 이름에 있다.

### 모듈 `hwpx.oxml.memo`

#### `hwpx.oxml.memo.HwpxOxmlMemo`

`hwpx.model.Memo` 와 같은 객체다. 설명은 그 이름에 있다.

### 모듈 `hwpx.oxml.paragraph`

#### `hwpx.oxml.paragraph.HwpxOxmlParagraph`

`hwpx.model.Paragraph` 와 같은 객체다. 설명은 그 이름에 있다.

### 모듈 `hwpx.oxml.table`

#### `hwpx.oxml.table.HwpxOxmlTable`

`hwpx.model.Table` 와 같은 객체다. 설명은 그 이름에 있다.

### 모듈 `hwpx.quality`

#### `hwpx.quality.QualityPolicy`

`hwpx.QualityPolicy` 와 같은 객체다. 설명은 그 이름에 있다.

#### `hwpx.quality.SavePipeline`

`hwpx.SavePipeline` 와 같은 객체다. 설명은 그 이름에 있다.

#### `hwpx.quality.VisualCompleteReport`

`hwpx.VisualCompleteReport` 와 같은 객체다. 설명은 그 이름에 있다.

### 모듈 `hwpx.tools.doc_diff`

#### `hwpx.tools.doc_diff.doc_diff`

`hwpx.doc_diff` 와 같은 객체다. 설명은 그 이름에 있다.

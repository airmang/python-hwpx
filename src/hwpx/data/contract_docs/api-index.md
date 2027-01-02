# 공개 API 색인

<!-- 이 파일은 scripts/generate_api_index.py 가 tests/data/public_surface.json 과 docstring 에서 만든다. 손으로 고치지 않는다. -->

`python-hwpx` 7.x 의 공개 이름 **전부**를 한 줄씩 적은 색인이다. 무엇을 하려는데 이름을 모를 때, XML 을 직접
고치기 전에, 여기서 먼저 찾는다. 여기 없는 이름은 약속이 아니다. 자세한 설명은 `help(객체)` 나
[API 참조](api_reference.md)에 있고, 자주 틀리는 것은 [알려진 함정](known-traps.md)에 있다.

읽는 법: `이름(인자)` → 돌려주는 것 — 설명. `*` 뒤의 인자는 이름을 붙여 준다. `= ...` 은 기본값이 있다는 뜻이다.
속성은 `(읽기)` 나 `(읽기·쓰기)` 로 적는다. 패키지 안에서는 `hwpx.capabilities.contract_document("api-index")` 가 이
글을 돌려준다.

- [문서 `HwpxDocument`](#index-doc): 열기, 저장, 문단·표·그림 더하기
- [이름공간 `doc.<이름>`](#index-namespaces): 표, 글, 스타일, 쪽, 각주·메모, 참조, 필드, 도형, 그림, 변경 추적, 부품
- [문서 모델](#index-model): 문단, 런, 표, 칸, 구역, 각주 같은 객체의 속성과 메서드
- [값 객체 `hwpx.objects`](#index-objects): 메서드가 주고받는 값
- [최상위 `hwpx`](#index-top) 와 [하위 모듈](#index-modules): 검증, 추출, 찾기, 패치 함수

(index-doc)=
## 문서 `HwpxDocument`

`from hwpx import HwpxDocument`. `HwpxDocument.open(path)` 나 `HwpxDocument.new()` 로 얻는다. 아래에서 `doc` 은 그 문서다.

- `doc.__enter__()`
- `doc.__exit__(exc_type, exc, tb)`
- `doc.__init__(package, root, *, managed_resources=..., validate_on_save=...)`
- `doc.__repr__()`
- `doc.add_heading(text=..., level=..., *, style=..., section=..., char_pr_id_ref=...)` → `Paragraph` — 개요 수준 *level* 의 제목 문단을 추가하고 반환한다.
- `doc.add_paragraph(text=..., *, section=..., para_pr_id_ref=..., style=..., char_pr_id_ref=..., include_run=..., inherit_style=...)` → `Paragraph` — Append a paragraph to the document and return it.
- `doc.add_picture(image_data, image_format, *, section=..., width=..., height=..., width_mm=..., height_mm=..., keep_aspect=..., alignment=..., brightness=..., contrast=..., effect=..., alpha=..., line_color=..., line_width_mm=..., crop=..., shadow=..., glow=..., soft_edge=..., reflection=..., para_pr_id_ref=..., style=..., char_pr_id_ref=...)` → `Picture` — Embed image data and place a picture object in a new paragraph.
- `doc.add_section(*, after=...)` → `Section` — Append a new empty section to the document.
- `doc.add_table(rows, cols, *, section=..., width=..., height=..., border_fill_id_ref=..., para_pr_id_ref=..., style=..., char_pr_id_ref=..., inherit_style=..., in_margins=..., treat_as_char=..., page_split=..., header_rows=...)` → `Table` — Create a table in a neutral new paragraph and return it.
- `doc.caret` (읽기) → `CaretPosition | None` — Where Hangul puts the caret when it opens the document (`settings.xml`'s `ha:CaretPosition`): `list_id_ref` (`0` is the body, every section's paragraphs in one row), `par…
- `doc.close()` — 문서가 관리하는 내부 패키지/스트림 자원을 정리합니다.
- `doc.conversion_report` (읽기) → `Hwp5ConversionReport | None` — What opening an `.hwp` file could not carry into the document model, as read-only counts by kind (`unconverted`, `dropped`);
- `doc.fields` (읽기) → `FieldsNamespace` — 누름틀·체크박스 양식개체.
- `doc.media` (읽기) → `MediaNamespace` — BinData 이진 항목과 그림 참조 관리.
- `HwpxDocument.new(*, inherit_style=..., empty_first_line=..., seed=..., now=...)` → `HwpxDocument` — Return a new blank document based on the default skeleton template.
- `doc.notes` (읽기) → `NotesNamespace` — 각주·미주·메모 — 본문 흐름 밖 주석.
- `HwpxDocument.open(source, *, seed=..., now=..., password=..., on_conversion_loss=...)` → `HwpxDocument` — Open *source* and return a `HwpxDocument` instance.
- `doc.oxml` (읽기) → `Document` — Return the low-level XML object tree representing the document.
- `doc.package` (읽기) → `HwpxPackage` — Return the `HwpxPackage` backing this document.
- `doc.page` (읽기) → `PageNamespace` — 쪽 기하 — 용지·여백·단·머리말/꼬리말·쪽번호.
- `doc.paragraphs` (읽기) → `tuple[Paragraph, ...]` — Return all paragraphs across every section (a tuple, in document order).
- `doc.parts` (읽기) → `PartsNamespace` — OPC 파트 접근 — `header.xml`·바탕쪽·이력·버전.
- `doc.refs` (읽기) → `RefsNamespace` — 책갈피·하이퍼링크.
- `doc.remove_section(section)` — Remove a section from the document.
- `doc.reset_caret()` → `CaretPosition` — Put the caret at the start of the body's first paragraph's text, where Hangul opens a document whose caret points at nothing (`listIDRef 0, paraIDRef 0`, `pos` after the…
- `doc.save(target, *, format=..., mode=..., fallback=..., quality=..., pipeline=...)` → `MutationReport` — Save pending changes to *target* — a file path or a writable binary stream — and return the `hwpx.mutation_report.MutationReport` receipt.
- `doc.sections` (읽기) → `tuple[Section, ...]` — Return the sections contained in the document (a tuple, in order).
- `doc.set_caret(paragraph, offset=...)` → `CaretPosition` — Put the caret at character *offset* of *paragraph* -- a paragraph of the body (`doc.paragraphs`);
- `doc.shapes` (읽기) → `ShapesNamespace` — 도형·차트·수식 등 인라인 개체 저작.
- `doc.styles` (읽기) → `StylesNamespace` — 서식 정의 — 스타일·문단모양·글자모양·테두리·글머리표.
- `doc.tables` (읽기) → `TablesNamespace` — 표 탐색·매핑·병합·경로 채움.
- `doc.text` (읽기) → `TextNamespace` — 텍스트 순회·검색·치환·내보내기.
- `doc.to_bytes(*, mode=..., fallback=..., format=...)` → `bytes` — Serialize pending changes and return the HWPX archive as bytes.
- `doc.tracking` (읽기) → `TrackingNamespace` — 변경추적(redline) 저작과 조회.
- `doc.validate()` → `ValidationReport` — Validate the current document state, as `hwpx-validate` does.

(index-namespaces)=
## 이름공간 `doc.<이름>`

### `doc.styles`

스타일 정의 컬렉션. 키는 스타일 id 문자열.

- `doc.styles.__contains__(key)`
- `doc.styles.__getitem__(key)`
- `doc.styles.__iter__()`
- `doc.styles.__len__()`
- `doc.styles.add_numbering(levels=...)` → `NumberingInfo` — 새 번호 정의(`hh:numbering`)를 만들고 그것을 읽은 값으로 돌려준다.
- `doc.styles.all` (읽기) → `dict[str, Style]` — 5.x `doc.styles` 와 같은 dict. 이 네임스페이스 자체도 매핑이다.
- `doc.styles.apply_list_format(*, paragraph=..., paragraphs=..., kind=..., level=..., bullet_char=..., number_format=..., start=..., continue_list=...)` → `ListFormatResult` — 글머리표/번호 문단 서식을 적용한다.
- `doc.styles.apply_paragraph_format(*, paragraph=..., paragraphs=..., alignment=..., line_spacing=..., indent_left_mm=..., indent_right_mm=..., first_line_indent_mm=..., spacing_before_pt=..., spacing_after_pt=..., outline_level=..., keep_with_next=..., keep_lines=..., page_break_before=..., column_break=..., bottom_border=..., border_color=..., border_width_mm=..., tab_stops=..., auto_tab_left=..., auto_tab_right=..., border=...)` → `ParagraphFormatResult` — 문단 서식을 사람 단위(mm·pt·%)로 적용한다.
- `doc.styles.border_fill(border_fill_id_ref)` → `BorderFillInfo | None` — `hh:borderFill` 하나를 값으로 읽는다(없는 id면 `None`).
- `doc.styles.border_fills` (읽기) → `dict[str, BorderFillInfo]` — 테두리/배경 정의(`hh:borderFill`) 전체(id 문자열 → `BorderFillInfo`).
- `doc.styles.bullet(bullet_id_ref)` → `Bullet | None` — The bullet definition (`hh:bullet`) whose id is the one given, or `None` when there is none (also for `None` or an empty id).
- `doc.styles.bullets` (읽기) → `dict[str, Bullet]` — The document's bullet definitions (`hh:bullet`), keyed by id.
- `doc.styles.char_properties` (읽기) → `Mapping[str, RunStyle]` — 글자 모양(`hh:charPr`) 전체, id(적힌 대로와 숫자로) → `RunStyle`. 읽을 때마다 머리를 그때 모습으로 읽는 읽기 전용 보기다(`.element`로 고친 것도 보인다). id 하나 찾기는 글자 모양 수와 상관없이 그 하나만 견주고, `len`·차례로 훑기는 모두를 견준다.
- `doc.styles.char_property(char_pr_id_ref)` → `RunStyle | None` — The character shape (`hh:charPr`) with the id given as a `RunStyle`, or `None` when there is none.
- `doc.styles.ensure_border_fill(*, border_color=..., border_width_mm=..., fill_color=..., fill_image=..., fill_gradient=..., active_borders=..., border_type=..., sides=..., base_border_fill_id_ref=...)` → `str` — 요청한 테두리/채우기의 `borderFill` id 를 보장하고 돌려준다.
- `doc.styles.ensure_bullet(char=..., *, char_pr_id_ref=..., auto_indent=..., use_instance_width=..., text_offset=..., text_offset_type=...)` → `str` — 글머리표 *char* 의 정의(`hh:bullet`) id 를 보장하고 돌려준다(같은 정의가 있으면 그 id).
- `doc.styles.ensure_font(face, *, lang=..., font_type=..., is_embedded=..., item_id=..., subst_face=..., subst_type=..., subst_is_embedded=..., subst_item_id=...)` → `str` — `hh:fontfaces` 에 *face* 를 선언하고(dedupe) 그 `hh:font` id 를 돌려준다.
- `doc.styles.ensure_memo_shape(*, width=..., line_width_mm=..., line_type=..., line_color=..., fill_color=..., active_color=..., memo_type=...)` → `str` — 요청한 메모 모양의 `memoPr` id 를 보장하고 돌려준다.
- `doc.styles.ensure_numbering(*, kind, levels=...)` → `tuple[str, ...]` — 글머리표/번호 정의를 보장하고 수준마다 그 문단 모양 id 를 돌려준다.
- `doc.styles.ensure_outline_styles()` → `tuple[Style, ...]` — 개요 1~10 스타일을 보장하고 수준 순서로 돌려준다(7.1).
- `doc.styles.ensure_paragraph_format(*, base_para_pr_id_ref=..., alignment=..., margins=..., heading=..., border=..., break_setting=..., tab_pr_id_ref=..., line_spacing=..., condense=...)` → `str` — 요청한 문단 모양의 `paraPr` id 를 보장하고 그 id 를 돌려준다.
- `doc.styles.ensure_run(*, bold=..., italic=..., underline=..., color=..., font=..., size=..., highlight=..., strike=..., underline_shape=..., underline_color=..., strike_shape=..., ratio=..., letter_spacing=..., shadow=..., script=..., outline=..., emboss=..., engrave=..., base_char_pr_id_ref=..., font_by_lang=..., letter_spacing_by_lang=...)` → `str` — 요청한 글자 서식의 `charPr` id 를 보장하고 그 id 를 돌려준다.
- `doc.styles.ensure_style(name, *, style_type=..., eng_name=..., para_pr_id_ref=..., char_pr_id_ref=..., next_style_id_ref=..., lang_id=..., lock_form=...)` → `str` — 이름이 *name* 인 스타일(`hh:style`)의 id 를 보장하고 돌려준다.
- `doc.styles.ensure_tab_definition(*, tab_stops=..., auto_tab_left=..., auto_tab_right=...)` → `str` — 탭 정의(`hh:tabPr`) id 를 보장하고 돌려준다(같은 정의가 있으면 그 id).
- `doc.styles.font_face(char_pr_id_ref, lang=...)` → `str | None` — 글자 모양 *char_pr_id_ref*가 *lang* 블록에서 가리키는 글꼴 이름.
- `doc.styles.fonts(lang=...)` → `dict[str, Font]` — `hh:fontface[@lang=lang]` 블록의 `hh:font` 목록(id 문자열 → `Font`).
- `doc.styles.get(key, default=...)` → `Style | None` — id 또는 이름으로 스타일을 찾고, 없으면 *default* 를 돌려준다.
- `doc.styles.items()` — D.items() -> a set-like object providing a view on D's items
- `doc.styles.keys()` — D.keys() -> a set-like object providing a view on D's keys
- `doc.styles.memo_shape(memo_shape_id_ref)` → `MemoShape | None` — The memo shape (`hh:memoPr`) whose id is the one given, or `None` when there is none (also for `None` or an empty id).
- `doc.styles.memo_shapes` (읽기) → `dict[str, MemoShape]` — The document's memo shapes (`hh:memoPr`), keyed by id.
- `doc.styles.misplaced_definitions()` → `tuple[MisplacedDefinitions, ...]` — id 가 목록 자리와 다른 머리 정의 목록(`charPr`·`paraPr`·`borderFill`·`tabPr`·`numbering`· `bullet`·`style`, 언어별 글꼴 목록 `font`)을 돌려준다. 없으면 빈 튜플.
- `doc.styles.names` (읽기) → `tuple[str, ...]` — 이 문서가 정의한 스타일 이름(한글 `name` 우선, 중복 제거)을 정의 순서로.
- `doc.styles.numbering(numbering_id_ref)` → `NumberingInfo | None` — 번호 정의 하나를 값으로 읽는다(없는 id면 `None`, 정수와 문자열을 모두 받는다).
- `doc.styles.numberings` (읽기) → `dict[str, NumberingInfo]` — 번호 정의(`hh:numbering`) 전체(id 문자열 → `NumberingInfo`).
- `doc.styles.outline_level(style)` → `int | None` — *style* 이 개요 스타일이면 그 수준(1~10), 아니면 `None`.
- `doc.styles.outline_style(level)` → `Style | None` — 개요 *level* 수준(1~10)의 스타일. 이 문서에 없으면 `None`.
- `doc.styles.paragraph_properties` (읽기) → `dict[str, ParagraphProperty]` — The document's paragraph shapes (`hh:paraPr`), keyed by id.
- `doc.styles.paragraph_property(para_pr_id_ref)` → `ParagraphProperty | None` — The paragraph shape (`hh:paraPr`) whose id is the one given, or `None` when there is none (also for `None` or an empty id).
- `doc.styles.put_definitions_in_id_order()` → `tuple[str, ...]` — id 가 목록 자리와 다른 정의 목록을 id 순으로 다시 놓고, 다시 놓은 목록 이름(`"charPr"` 등)을 돌려준다.
- `doc.styles.remove_style(style, *, replacement=...)` — 스타일 하나를 지운다.
- `doc.styles.remove_unused_definitions(kinds=...)` → `dict[str, tuple[str, ...]]` — 목록 **끝에** 붙은, 아무도 가리키지 않는 서식 정의를 지우고 지운 id 를 돌려준다.
- `doc.styles.replace_font(src_face, dst_face, *, langs=..., font_type=...)` → `FontReplaceReport` — 글꼴 *src_face*를 문서 전체에서 *dst_face*로 바꾼다.
- `doc.styles.resolve(spec)` → `Style` — *spec* 을 스타일 하나로 해석한다. 실패하면 typed error 로 말한다.
- `doc.styles.set_char_property(char_pr_id_ref, *, size=..., font=..., font_by_lang=..., color=..., highlight=..., bold=..., italic=..., underline=..., strike=..., superscript=..., subscript=..., letter_spacing=..., ratio=...)` → `int` — 글자 모양 정의(`hh:charPr`) 하나를 **제자리에서** 고친다. 사본을 만들지 않는다.
- `doc.styles.set_numbering_level(numbering, level, *, text=..., number_format=..., start=..., auto_indent=..., use_instance_width=..., text_offset=..., text_offset_type=...)` — 번호 정의 *numbering* (`NumberingInfo` 나 id)의 *level* 수준(1~10)을 고친다.
- `doc.styles.set_style_format(style, *, size=..., font=..., font_by_lang=..., color=..., highlight=..., bold=..., italic=..., underline=..., strike=..., superscript=..., subscript=..., letter_spacing=..., ratio=..., alignment=..., line_spacing=..., indent_left_mm=..., indent_right_mm=..., first_line_indent_mm=..., spacing_before_pt=..., spacing_after_pt=...)` — 있는 스타일(이름·영문 이름·id)의 글자 모양·문단 모양을 고친다. 한/글의 스타일 고치기와 같다.
- `doc.styles.tab_properties` (읽기) → `dict[str, TabDefinition]` — `hh:tabPr` 정의 전체(id → `TabDefinition`, `tab_stops`에 각 `hh:tabItem`을 담는다). 문단의 탭 정의는 `doc.styles.paragraph_property(p.para_pr_id_ref).tab_pr_id_ref`로 참조 id를 얻은 뒤 이 매핑(또는 `…
- `doc.styles.tab_property(tab_pr_id_ref)` → `TabDefinition | None` — The tab definition (`hh:tabPr`) whose id is the one given, or `None` when there is none (also for `None` or an empty id).
- `doc.styles.values()` — D.values() -> an object providing a view on D's values

### `doc.tables`

표 탐색·매핑·병합·구조 편집.

- `doc.tables.__getitem__(index)`
- `doc.tables.__iter__()`
- `doc.tables.__len__()`
- `doc.tables.all` (읽기) → `tuple[Table, ...]` — 본문 문단에 바로 놓인 표를 문서 순서로.
- `doc.tables.check_column_widths(cols, *, width, column_widths=..., in_margins=..., col_spans=...)` → `TableWidthCheck` — 표를 만들기 전에 열마다 필요한 최소 너비와 병합 칸의 합산 조건을 확인한다.
- `doc.tables.delete_columns(table, cols)` — 열을 지우고 그 폭을 남은 열에 나눈다. 모든 열은 지울 수 없다.
- `doc.tables.delete_rows(table, rows)` — 행을 지운다. 모든 행은 지울 수 없다(표 삭제를 쓴다).
- `doc.tables.fix_page_overflow(*, scope=...)` → `tuple[Table, ...]` — 한/글이 쪽 끝에서 잘라 그릴 본문 표를 쪽을 넘어 흐르게 고치고, 고친 표를 돌려준다.
- `doc.tables.insert_columns(table, ref_col, count=..., *, side=..., copy_content=...)` — `ref_col` 열 오른쪽(`side="left"`면 왼쪽)에 빈 열 `count`개를 한/글처럼 넣는다(표가 넓어진다).
- `doc.tables.insert_rows(table, ref_row, count=..., *, side=..., copy_content=...)` — `ref_row` 행 아래(`side="above"`면 위)에 빈 행 `count`개를 한/글처럼 넣는다.
- `doc.tables.map()` → `TableMapResult` — 모든 표의 위치·모양·헤더 미리보기를 담은 간결 지도.
- `doc.tables.merge_cells(table, cell_range)` → `TableCell` — `"A1:B2"` 범위를 병합하고 살아남은 셀을 돌려준다.
- `doc.tables.split_cell(table, row, col, *, rows=..., cols=...)` — (`row`, `col`) 칸을 `rows` 줄 × `cols` 칸으로 나눈다(한/글의 셀 나누기).
- `doc.tables.with_nested` (읽기) → `tuple[Table, ...]` — 본문의 표와 그 칸 안의 표(중첩 포함)를 표 지도(`map`)와 같은 순서·번호로.

### `doc.fields`

누름틀·체크박스 양식개체.

- `doc.fields.add(name, *, prompt=..., memo=..., editable=..., paragraph=..., section=...)` → `FormField` — 누름틀(form field)을 만들고 그 라이브 뷰를 돌려준다.
- `doc.fields.add_check_box(caption, *, checked=..., name=..., paragraph=..., section=...)` → `CheckBox` — 체크박스 양식개체를 만들고 그 라이브 뷰를 돌려준다.
- `doc.fields.add_combo_box(text=..., *, editable_text=..., name=..., paragraph=..., section=...)` → `ComboBox` — 콤보 상자를 한/글이 새로 만드는 모양 그대로 만들고 그 라이브 뷰를 돌려준다.
- `doc.fields.add_edit_box(text=..., *, multi_line=..., read_only=..., name=..., paragraph=..., section=...)` → `EditBox` — 입력 상자를 한/글이 새로 만드는 모양 그대로 만들고 그 라이브 뷰를 돌려준다.
- `doc.fields.add_radio_button(caption, *, group=..., checked=..., name=..., paragraph=..., section=...)` → `RadioButton` — 라디오 단추를 한/글이 새로 만드는 모양 그대로 만들고 그 라이브 뷰를 돌려준다.
- `doc.fields.all` (읽기) → `tuple[FormField, ...]` — 문서의 모든 누름틀을 문서 순서로.
- `doc.fields.buttons` (읽기) → `tuple[Button, ...]` — 문서의 모든 명령 단추(`hp:btn`)를 문서 순서로. `caption` 은 단추에 적힌 글(읽기만).
- `doc.fields.cells` (읽기) → `tuple[CellField, ...]` — 이름 붙은 표 칸(한/글 "셀 필드")을 문서 순서로. 본문 표와 그 칸 안의 표를 본다.
- `doc.fields.check_boxes` (읽기) → `tuple[CheckBox, ...]` — 문서의 모든 체크박스를 문서 순서로.
- `doc.fields.combo_boxes` (읽기) → `tuple[ComboBox, ...]` — 문서의 모든 콤보 상자(`hp:comboBox`)를 문서 순서로. `items` 는 항목 목록, `value` 는 고른 값.
- `doc.fields.edit_boxes` (읽기) → `tuple[EditBox, ...]` — 문서의 모든 입력 상자(`hp:edit`)를 문서 순서로. `text` 를 읽고 쓴다.
- `doc.fields.fill(value, *, index=..., field_id=..., name=..., fit=..., box_width=..., font_pt=..., char_pr_id_ref=...)` → `FieldFillResult` — 누름틀 하나를 채우고 채움 결과를 돌려준다.
- `doc.fields.fill_cell(value, *, name, index=...)` → `tuple[CellField, ...]` — 이름이 *name* 인 셀 필드의 글을 *value* 로 바꾸고, 바꾼 셀 필드들을 돌려준다.
- `doc.fields.fill_many(values, *, fit=..., box_width=..., font_pt=..., char_pr_id_ref=...)` → `dict[str, FieldFillResult]` — 여러 누름틀을 이름으로 한꺼번에 채우고 이름마다 채움 결과를 돌려준다.
- `doc.fields.fill_text_box(value, *, name, index=...)` → `tuple[TextBoxField, ...]` — 이름이 *name* 인 글상자의 글을 *value* 로 바꾸고, 바꾼 글상자들을 돌려준다.
- `doc.fields.formulas` (읽기) → `tuple[FormulaField, ...]` — 한/글이 저장한 표 계산식(`fieldBegin type="FORMULA"`)을 문서 순서로. 본문 표와 그 칸 안의 표를 본다.
- `doc.fields.radio_buttons` (읽기) → `tuple[RadioButton, ...]` — 문서의 모든 라디오 단추(`hp:radioBtn`)를 문서 순서로.
- `doc.fields.set_check_box(checked, *, index=..., name=...)` → `CheckBox` — 체크박스 상태를 바꾸고 그 라이브 뷰를 돌려준다.
- `doc.fields.text_boxes` (읽기) → `tuple[TextBoxField, ...]` — 이름 붙은 글상자를 문서 순서로. 한/글은 이름(`hp:drawText@name`)이 있는 글상자를 필드로 보고 필드 목록에 넣고 이름으로 채운다. 이름 없는 글상자는 뺀다.

### `doc.shapes`

도형·차트·수식 등 인라인 개체 저작.

- `doc.shapes.add_arc(width=..., height=..., *, corner=..., arc_type=..., line_color=..., line_width_mm=..., fill_color=..., treat_as_char=..., paragraph=..., section=...)` → `Shape` — 사분원(호)을 넣는다(`corner`로 꼭짓점 위치, `arc_type`으로 NORMAL/PIE/CHORD).
- `doc.shapes.add_chart(chart_xml, *, paragraph=..., section=..., treat_as_char=..., char_pr_id_ref=..., width=..., height=...)` → `InlineObject` — ECMA-376 `c:chartSpace` 를 차트 개체로 넣는다.
- `doc.shapes.add_composed_character(text, char_pr_id_refs=..., *, frame=..., inner_size=..., arrangement=..., paragraph=..., section=..., char_pr_id_ref=...)` → `ComposedCharacter` — 글자 겹치기(원문자·합자)를 넣고 `composed_characters` 가 읽는 `ComposedCharacter` 를 돌려준다.
- `doc.shapes.add_connector(start, end, *, start_side=..., end_side=..., kind=..., line_color=..., line_width_mm=..., paragraph=...)` → `Shape` — 두 도형을 잇는 연결선을 넣는다(각 도형 상자의 한 변 가운데: top/right/bottom/left).
- `doc.shapes.add_container(members, *, treat_as_char=..., paragraph=..., section=...)` → `Shape` — 도형을 그룹으로 묶는다(`ContainerMember.rect`/`.ellipse`/`.polygon`/`.line`/ `.text_box`/`.picture`/`.group`으로 각 부재를 그룹 로컬 좌표로 만들어 넘긴다).
- `doc.shapes.add_curve(points_mm, *, closed=..., line_color=..., line_width_mm=..., fill_color=..., treat_as_char=..., paragraph=..., section=...)` → `Shape` — 곡선을 넣는다(앵커는 mm, 2개 이상, 닫으면 3개 이상).
- `doc.shapes.add_drop_cap(character, *, width, height, kind=..., paragraph=..., section=..., char_pr_id_ref=..., para_pr_id_ref=...)` → `InlineObject` — 문단 첫 글자 장식(drop cap) — 실코퍼스 실측 기반, 모양 `kind="TripleLine"`(세 줄)과 `"DoubleLine"`(두 줄)을 지원(`hwpx.oxml.drop_cap` 독스트링 참조). *width*/*height*는 HWPUNIT, 자동 계산 안 함(실측된 공식이 없음).
- `doc.shapes.add_ellipse(width=..., height=..., *, line_color=..., line_width_mm=..., fill_color=..., treat_as_char=..., paragraph=..., section=..., original_size=...)` → `Shape` — 타원을 넣는다. *original_size*는 `add_rectangle`과 같다.
- `doc.shapes.add_equation(script, *, paragraph=..., section=..., font_size=..., char_pr_id_ref=..., font=..., width=..., height=..., base_line=...)` → `Equation` — EqEdit 스크립트를 수식 개체로 넣는다.
- `doc.shapes.add_line(start_x=..., start_y=..., end_x=..., end_y=..., *, line_color=..., line_width_mm=..., treat_as_char=..., paragraph=..., section=...)` → `Shape` — 직선을 넣는다. 좌표는 HWPUNIT, 선 굵기 *line_width_mm* 는 mm(0 은 선 없음).
- `doc.shapes.add_polygon(points_mm, *, line_color=..., line_width_mm=..., fill_color=..., treat_as_char=..., paragraph=..., section=..., closed=...)` → `Shape` — 다각형을 넣는다(꼭짓점은 mm, 자기 bbox 좌상단 원점 로컬 좌표계로 배치).
- `doc.shapes.add_rectangle(width=..., height=..., *, ratio=..., line_color=..., line_width_mm=..., fill_color=..., treat_as_char=..., paragraph=..., section=..., original_size=...)` → `Shape` — 사각형을 넣는다(`ratio` 로 모서리 둥글기).
- `doc.shapes.add_ruby(text, ruby_text, *, position=..., alignment=..., size_ratio=..., option=..., style_id_ref=..., paragraph=..., section=..., char_pr_id_ref=...)` → `Ruby` — 덧말을 넣고 `rubies` 가 읽는 `Ruby` 를 돌려준다.
- `doc.shapes.composed_characters` (읽기) → `tuple[ComposedCharacter, ...]` — 문서의 모든 글자 겹치기(`hp:compose`)를 문서 순서로, `rubies` 와 같은 자리에서.
- `doc.shapes.equations` (읽기) → `tuple[Equation, ...]` — 문서 본문의 수식 전부를 문서 순서로 돌려준다.
- `doc.shapes.remove_unused_charts()` → `tuple[str, ...]` — 어떤 차트도 가리키지 않는 차트 파트(`Chart/...`)를 모두 지우고, 지운 파트 이름을 돌려준다.
- `doc.shapes.rubies` (읽기) → `tuple[Ruby, ...]` — 문서의 모든 덧말(`hp:dutmal`)을 문서 순서로. 본문뿐 아니라 표 칸·글상자·머리말· 꼬리말·각주·미주·바탕쪽의 것도 본다(메모 본문은 뺀다).

### `doc.media`

BinData 이진 항목과 그림 참조 관리.

- `doc.media.add_image(image_data, image_format, *, item_id=...)` → `BinaryItem` — 이미지를 패키지에 넣고 그 이진 항목을 돌려준다.
- `doc.media.images` (읽기) → `tuple[BinaryItem, ...]` — 패키지가 품은 이진 이미지 항목 목록.
- `doc.media.pictures` (읽기) → `tuple[Picture, ...]` — 문서 본문의 그림 개체 전부를 문서 순서로 돌려준다.
- `doc.media.remove_image(item_id, *, force=...)` → `bool` — 이진 항목을 제거한다. 없으면 `False`.
- `doc.media.remove_unused_images()` → `tuple[BinaryItem, ...]` — 문서가 어디서도 가리키지 않는 이진 항목을 모두 지우고, 지운 항목을 돌려준다.
- `doc.media.replace_picture(image_data, image_format, *, index=..., old_item_id=..., remove_orphaned=..., item_id=...)` → `PictureReplacement` — 그림 개체가 가리키는 이진 항목을 새 이미지로 바꾼다.

### `doc.notes`

각주·미주·메모 — 본문 흐름 밖 주석.

- `doc.notes.add_endnote(text, *, paragraph=..., section=..., char_pr_id_ref=..., offset=...)` → `Note` — 문서 끝 미주를 *paragraph* (문단 객체나 번호) 끝에 단다. 주지 않으면 *section* 끝에 새 문단을 만든다.
- `doc.notes.add_footnote(text, *, paragraph=..., section=..., char_pr_id_ref=..., offset=...)` → `Note` — 쪽 아래 각주를 *paragraph* (문단 객체나 번호) 끝에 단다. 주지 않으면 *section* 끝에 새 문단을 만든다.
- `doc.notes.add_memo(text=..., *, paragraph=..., section=..., memo_id=..., char_pr_id_ref=..., attributes=..., paragraph_text=..., field_id=..., author=..., created=..., number=..., paragraph_char_pr_id_ref=..., match=..., index=...)` → `Memo` — 메모를 만든다. `paragraph` 를 주면 그 문단에 메모를 건다(앵커).
- `doc.notes.attach(paragraph, memo, *, field_id=..., author=..., created=..., number=..., char_pr_id_ref=..., match=..., index=...)` → `Memo` — 이미 있는 메모를 문단에 앵커로 걸고 그 메모를 돌려준다.
- `doc.notes.endnotes` (읽기) → `tuple[Note, ...]` — 문서의 모든 미주를 문서 순서로. 표 칸·글상자 안의 것도 본다.
- `doc.notes.footnotes` (읽기) → `tuple[Note, ...]` — 문서의 모든 각주를 문서 순서로. 표 칸·글상자 안의 것도 본다.
- `doc.notes.memos` (읽기) → `tuple[Memo, ...]` — 모든 섹션의 메모를 문서 순서로.
- `doc.notes.remove_memo(memo)` — 메모와 그 앵커를 제거한다.
- `doc.notes.set_memo_shape(memo_shape_id_ref, *, section=...)` — 구역의 메모가 그려질 메모 모양(`hh:memoPr`)을 정한다.

### `doc.refs`

책갈피·하이퍼링크.

- `doc.refs.add_bookmark(name, *, paragraph=..., section=..., offset=...)` → `Bookmark` — 책갈피를 넣는다. 상호참조·목차의 앵커가 된다. `bookmarks` 가 읽는 `Bookmark` 를 돌려준다.
- `doc.refs.add_cross_reference(target, *, content_type=..., hyperlink=..., paragraph=..., section=...)` → `CrossReference` — 상호 참조를 *paragraph* 끝에(없으면 *section* 끝 새 문단에) 한/글이 쓰는 모양으로 넣는다.
- `doc.refs.add_hyperlink(url, display_text, *, paragraph=..., section=..., char_pr_id_ref=..., field_char_pr_id_ref=...)` → `Hyperlink` — 표시 문자열을 가진 하이퍼링크를 넣는다. `hyperlinks` 가 읽는 `Hyperlink` 를 돌려준다.
- `doc.refs.add_table_of_contents(*, index=..., section=..., title=..., levels=..., leader=..., hyperlink=..., lists=..., styles=...)` → `TableOfContents` — *section* 의 *index* 번째 문단 자리에 차례를 넣고 돌려준다(*section* 을 주지 않으면 첫 구역).
- `doc.refs.bookmarks` (읽기) → `tuple[Bookmark, ...]` — 문서의 모든 책갈피를 문서 순서로. 표 칸과 개체 안의 것도 본다.
- `doc.refs.cross_references` (읽기) → `tuple[CrossReference, ...]` — 문서의 모든 상호 참조(`fieldBegin type="CROSSREF"`)를 문서 순서로.
- `doc.refs.hyperlinks` (읽기) → `tuple[Hyperlink, ...]` — 문서의 모든 하이퍼링크를 문서 순서로. 표 칸·글상자·각주·머리말 안의 것도 본다.
- `doc.refs.tables_of_contents` (읽기) → `tuple[TableOfContents, ...]` — 문서의 모든 차례(`fieldBegin type="TABLEOFCONTENTS"`)를 문서 순서로.

### `doc.tracking`

변경추적(redline) 저작과 조회.

- `doc.tracking.accept(change=..., *, author=...)` → `tuple[TrackedChange, ...]` — 변경을 수락하고 수락한 변경들을 돌려준다.
- `doc.tracking.add_change(change_type, *, author=..., date=...)` → `TrackedChange` — 변경 항목만 등록한다(저수준 — 본문은 건드리지 않는다).
- `doc.tracking.author(author_id_ref)` → `TrackChangeAuthor | None` — id 로 작성자 하나를 찾는다.
- `doc.tracking.authors` (읽기) → `dict[str, TrackChangeAuthor]` — 변경 작성자 표(id → 작성자).
- `doc.tracking.change(change_id_ref)` → `TrackedChange | None` — id 로 변경 기록 하나를 찾는다(`changes` 의 그 값). 없으면 `None`.
- `doc.tracking.changes` (읽기) → `tuple[TrackedChange, ...]` — 문서의 변경 기록을 문서 순서로(`insert`·`delete` 가 돌려주는 것과 같은 `TrackedChange`).
- `doc.tracking.delete(paragraph, *, match=..., author=..., date=...)` → `TrackedChange` — 문단(또는 그 안의 *match*)을 삭제로 표시한다.
- `doc.tracking.insert(paragraph, text, *, author=..., date=..., char_pr_id_ref=...)` → `TrackedChange` — 삽입으로 표시된 텍스트를 문단 끝에 넣는다.
- `doc.tracking.reject(change=..., *, author=...)` → `tuple[TrackedChange, ...]` — 변경을 거절하고 거절한 변경들을 돌려준다.
- `doc.tracking.replace(paragraph, old, new, *, author=..., date=...)` → `TrackedReplacement` — *old* 를 삭제로, *new* 를 삽입으로 표시한다.

### `doc.page`

쪽 기하 — 용지·여백·단·머리말/꼬리말·쪽번호·격자·줄번호.

- `doc.page.add_number_restart(paragraph, *, number=..., kind=...)` → `NumberRestart` — *paragraph* 부터 *kind* 의 진행 번호를 *number* 로 다시 시작하는 새 번호 지정(`hp:newNum`)을 넣는다.
- `doc.page.add_page_hiding(paragraph, *, header=..., footer=..., master_page=..., border=..., fill=..., page_num=...)` → `PageHiding` — *paragraph* 가 있는 쪽에서만 지정한 요소를 숨기는 감추기(`hp:pageHiding`)를 넣는다.
- `doc.page.auto_numbers(*, section=...)` → `tuple[AutoNumber, ...]` — 구역의 자동 번호(`hp:autoNum`)를 문서 순서로: 본문·표 칸·글상자·캡션·머리말·꼬리말·각주의 것.
- `doc.page.columns(*, section=...)` → `tuple[ColumnDefinition, ...]` — 구역의 단 설정을 문서 순서로 돌려준다.
- `doc.page.endnote_shape(*, section=...)` → `NoteShapeInfo` — 구역의 미주 모양(`hp:endNotePr`). `footnote_shape` 와 같은 값.
- `doc.page.footer(*, page_type=..., section=...)` → `HeaderFooter | None` — *page_type* 쪽의 꼬리말, 없으면 None. `set_footer(page_type=...)` 의 읽기 짝.
- `doc.page.footers(*, section=...)` → `tuple[HeaderFooter, ...]` — 구역의 꼬리말을 모두 모델 객체로(`headers` 와 같다).
- `doc.page.footnote_shape(*, section=...)` → `NoteShapeInfo` — 구역의 각주 모양(`hp:footNotePr`): 번호 형식, 구분선, 간격, 번호 매기기, 놓는 곳.
- `doc.page.grid(*, section=...)` → `SectionGrid` — 줄/글자 격자 설정.
- `doc.page.header(*, page_type=..., section=...)` → `HeaderFooter | None` — *page_type* 쪽의 머리말, 없으면 None. `set_header(page_type=...)` 의 읽기 짝.
- `doc.page.headers(*, section=...)` → `tuple[HeaderFooter, ...]` — 구역의 머리말을 모두(쪽 종류마다 하나: `BOTH`·`ODD`·`EVEN`) 모델 객체로.
- `doc.page.line_numbers(*, section=...)` → `LineNumberShape` — 줄번호 표시 규칙.
- `doc.page.margins(*, section=...)` → `PageMargins` — 현재 여백.
- `doc.page.master_page_refs(*, section=...)` → `tuple[str, ...]` — 이 절이 참조하는 바탕쪽 id(`hp:masterPage/@idRef`) 목록.
- `doc.page.number_restarts(*, section=...)` → `tuple[NumberRestart, ...]` — 구역의 새 번호 컨트롤(`hp:newNum`, `add_number_restart` 가 넣는 것)을 문서 순서로.
- `doc.page.page_border(*, page_type=..., section=...)` → `PageBorder | None` — 구역의 쪽 테두리·배경(`hp:pageBorderFill`) 하나. 그 쪽 종류(`BOTH`·`EVEN`·`ODD`)의 것이 없으면 None.
- `doc.page.page_hidings(*, section=...)` → `tuple[PageHiding, ...]` — 구역의 감추기 컨트롤(`hp:pageHiding`, `add_page_hiding` 이 넣는 것)을 문서 순서로.
- `doc.page.page_number_controls(*, section=...)` → `tuple[PageNumberControl, ...]` — 구역의 쪽 번호 컨트롤(`hp:pageNum`, 한/글 "쪽 번호 매기기")의 위치·형식을 문서 순서로.
- `doc.page.remove_footer(*, page_type=..., section=...)` — 쪽 꼬리말을 제거한다.
- `doc.page.remove_header(*, page_type=..., section=...)` — 쪽 머리말을 제거한다.
- `doc.page.remove_master_page_reference(master_page_id, *, section=...)` → `bool` — 이 구역과 바탕쪽 *master_page_id* (id 나 `MasterPage`)의 연결을 끊는다. 끊은 연결이 있으면 True.
- `doc.page.set_columns(col_count=..., *, col_type=..., layout=..., same_size=..., same_gap=..., column_widths=..., separator_type=..., separator_width_mm=..., separator_color=..., paragraph=..., section=...)` → `InlineObject` — 단(段) 정의를 삽입한다. *paragraph* 는 문단 객체나 인덱스다.
- `doc.page.set_endnote_shape(*, number_format=..., user_char=..., prefix=..., suffix=..., superscript=..., numbering=..., start=..., placement=..., beneath_text=..., separator_type=..., separator_width_mm=..., separator_color=..., separator_length=..., between_notes=..., below_line=..., above_line=..., section=...)` — 구역의 미주 모양을 바꾼다(`set_footnote_shape` 와 같은 인자).
- `doc.page.set_footer(*, text=..., content=..., page_type=..., section=..., keep_page_number=...)` → `HeaderFooter` — 쪽 꼬리말을 설정한다. `text=` 또는 `content=` 중 하나.
- `doc.page.set_footnote_shape(*, number_format=..., user_char=..., prefix=..., suffix=..., superscript=..., numbering=..., start=..., placement=..., beneath_text=..., separator_type=..., separator_width_mm=..., separator_color=..., separator_length=..., between_notes=..., below_line=..., above_line=..., section=...)` — 구역의 각주 모양을 바꾼다. 주지 않은 값은 그대로 둔다(`footnote_shape` 의 짝).
- `doc.page.set_grid(*, line_grid=..., char_grid=..., wonggoji_format=..., section=...)` — 줄/글자 격자(원고지 형식 포함)를 설정한다.
- `doc.page.set_header(*, text=..., content=..., page_type=..., section=..., keep_page_number=...)` → `HeaderFooter` — 쪽 머리말을 설정한다. `text=` 또는 `content=` 중 하나.
- `doc.page.set_line_numbers(*, restart_type=..., count_by=..., distance=..., start_number=..., section=...)` — 줄번호 재시작·간격·시작값을 설정한다.
- `doc.page.set_margins(*, left=..., right=..., top=..., bottom=..., header=..., footer=..., gutter=..., section=...)` — 여백을 **HWPUNIT** 으로 설정한다(정밀 변형).
- `doc.page.set_master_page(master_page_id, *, section=...)` — 이 절이 바탕쪽(`doc.parts.add_master_page`가 돌려준 `MasterPage` 나 그 id)을 참조하도록 등록한다(6.13 트레인㊻). 이미 참조 중이면 아무 일도 안 한다(멱등). 연결을 끊는 쪽은 `remove_master_page_reference`.
- `doc.page.set_page_border(*, page_type=..., border_fill_id_ref=..., text_border=..., header_inside=..., footer_inside=..., fill_area=..., offset_left=..., offset_right=..., offset_top=..., offset_bottom=..., section=...)` — 구역의 쪽 테두리·배경을 바꾸거나 만든다. 주지 않은 값은 그대로 둔다(`page_border` 의 짝).
- `doc.page.set_page_number(*, target=..., page_type=..., format=..., alignment=..., position=..., prefix=..., suffix=..., format_type=..., control=..., section=...)` → `HeaderFooter` — 쪽 번호를 머리말/꼬리말에 넣는다. *alignment* 는 번호 문단의 정렬(`Alignment` 나 그 이름)이다.
- `doc.page.set_size(*, width=..., height=..., orientation=..., gutter_type=..., section=...)` — 용지 크기를 **HWPUNIT** 으로 설정한다(정밀 변형).
- `doc.page.set_start_numbers(*, page_starts_on=..., page=..., picture=..., table=..., equation=..., section=...)` — 구역의 시작 번호를 바꾼다. 주지 않은 값은 그대로 둔다.
- `doc.page.set_text_direction(direction=..., *, vertical_header_footer=..., section=...)` — 글자 방향(세로쓰기 포함)을 설정한다.
- `doc.page.set_visibility(*, hide_first_header=..., hide_first_footer=..., hide_first_master_page=..., hide_first_page_num=..., hide_first_empty_line=..., show_line_number=..., border=..., fill=..., section=...)` — 첫 쪽 숨김 플래그와 줄번호 표시 여부를 설정한다.
- `doc.page.setup(*, paper_size=..., width_mm=..., height_mm=..., orientation=..., margins_mm=..., margin_left_mm=..., margin_right_mm=..., margin_top_mm=..., margin_bottom_mm=..., header_margin_mm=..., footer_margin_mm=..., gutter_mm=..., columns=..., column_gap_mm=..., section=...)` → `PageSetup` — 용지·여백·단을 **mm 단위**로 한 번에 설정하고 결과를 돌려준다.
- `doc.page.size(*, section=...)` → `PageSize` — 현재 용지 크기.
- `doc.page.start_numbers(*, section=...)` → `StartNumbers` — 구역의 시작 번호(`hp:startNum`): 쪽·그림·표·수식. 0이면 앞 구역에서 이어 센다.
- `doc.page.text_direction(*, section=...)` → `str` — 글자 방향: `"HORIZONTAL"`(가로쓰기)·`"VERTICAL"`·`"VERTICALALL"`(세로쓰기).
- `doc.page.vertical_header_footer(*, section=...)` → `bool` — 머리말/꼬리말도 세로로 쓰는지(`hp:secPr/@textVerticalWidthHead`). 쓰기는 `set_text_direction(vertical_header_footer=...)`.
- `doc.page.visibility(*, section=...)` → `SectionVisibility` — 첫 쪽 숨김 플래그와 줄번호 표시 여부.

### `doc.text`

텍스트 순회·검색·치환·평문 내보내기.

- `doc.text.apply_changes(changes, *, check_overflow=...)` → `TextChangeReport` — `{id: 새 글}` 을 한 번에 적용하고 id마다 결과를 보고한다.
- `doc.text.find(pattern, *, regex=..., where=...)` → `tuple[TextMatch, ...]` — *pattern* 이 나오는 곳을 문서 순서로 모두 돌려준다(`TextMatch` 의 tuple).
- `doc.text.find_runs(*, text_color=..., underline_type=..., underline_color=..., char_pr_id_ref=...)` → `tuple[Run, ...]` — 본문 런 가운데 주어진 서식 조건을 모두 만족하는 런을 문서 순서로 돌려준다.
- `doc.text.highlight(paragraph, match=..., *, color=..., start=..., end=...)` → `Highlight` — *match* 의 첫 등장을 형광펜(`markpenBegin`/`markpenEnd`)으로 감싼다.
- `doc.text.highlight_span(start_paragraph, start, end_paragraph, end, *, color=...)` → `tuple[Highlight, ...]` — *start_paragraph* 의 글자 *start* 부터 *end_paragraph* 의 글자 *end* 앞까지 칠하고, 문단마다 하나씩 돌려준다.
- `doc.text.highlights` (읽기) → `tuple[Highlight, ...]` — 문서의 모든 형광펜 구간을 문서 순서로 돌려준다(`highlight` 가 넣는 것). 본문만이 아니라 표 칸·글상자·캡션·머리말·꼬리말·각주·메모·바탕쪽의 문단도 본다(`iter_paragraphs` 의 문단).
- `doc.text.iter_blocks()` → `Iterator[TextBlock]` — 본문 문단과 표 칸 문단(칸 안 표 포함)을 문서 순서대로, 안정적인 id와 함께 내놓는다.
- `doc.text.iter_objects(*, kinds=..., where=...)` → `Iterator[ObjectPlace]` — 문서의 **모든** 개체(표·그림·수식·도형·OLE·차트·동영상·글맵시)를 문서 순서로, 자리와 함께.
- `doc.text.iter_paragraphs(*, where=...)` → `Iterator[ParagraphPlace]` — 문서의 **모든** 문단을 문서 순서로, 어디에 있는지와 함께 내놓는다.
- `doc.text.iter_runs()` → `Iterator[Run]` — 본문 문단(`doc.paragraphs`)의 런을 문서 순서로 하나씩 내놓는다(문단 하나의 런은 `paragraph.runs`).
- `doc.text.outline(*, max_chars=..., max_items=..., max_block_chars=..., after=...)` → `TextOutline` — 글자가 있는 덩어리를 `{"id", "where", "text"}` 목록으로, 글자 예산 안에서 돌려준다.
- `doc.text.plain(*, paragraph_separator=..., section_separator=..., include_tables=..., tab_token=..., masking_policy=..., list_labels=..., notes=..., tracked_deletions=..., **kwargs)` → `str` — 본문을 한/글의 "텍스트로 저장"처럼 평문으로 내보낸다.
- `doc.text.replace(search, replacement, *, regex=..., text_color=..., underline_type=..., underline_color=..., char_pr_id_ref=..., limit=..., everywhere=...)` → `int` — 서식 조건에 맞는 런 안에서 *search* 를 바꾸고 치환 횟수를 돌려준다.

### `doc.parts`

OPC 파트 접근 — `header.xml`·바탕쪽·이력·버전.

- `doc.parts.add_master_page(*, text=..., page_type=..., page_number=..., page_duplicate=..., page_front=..., section=...)` → `MasterPage` — 새 바탕쪽 파트를 만들고 `master_pages` 가 읽는 `MasterPage` 를 돌려준다(id 는 `.id`).
- `doc.parts.begin_numbers` (읽기) → `BeginNumbers` — 문서 전체의 시작 번호(`hh:beginNum`): 쪽·각주·미주·그림·표·수식.
- `doc.parts.clear_document_authors()` → `tuple[str, ...]` — 문서 정보의 사람 이름 — 만든 사람(`creator`)과 마지막 저장한 사람(`lastsaveby`) — 을 비우고, 비운 칸을 문서 순서대로 돌려준다(값이 있던 칸만).
- `doc.parts.clear_document_metadata(*, keep=..., timestamp=...)` → `tuple[str, ...]` — `opf:metadata`에서 *keep* 밖의 필드를 모두 비우고, 비운 키를 문서 순서대로 돌려준다.
- `doc.parts.clear_preview()` → `tuple[str, ...]` — 패키지에 저장된 미리 보기를 비우고, 바꾼 파트 이름을 돌려준다.
- `doc.parts.document_options` (읽기) → `DocumentOptions` — 문서 옵션·호환 설정(`hh:compatibleDocument`·`hh:docOption`)의 읽기 값.
- `doc.parts.headers` (읽기) → `tuple[HeaderPart, ...]` — 문서가 참조하는 `Contents/header.xml` 파트들.
- `doc.parts.histories` (읽기) → `tuple[History, ...]` — 매니페스트가 참조하는 문서 이력 파트들. `.to_model()`로 `History`를 얻는다. **스키마 전용**: 실코퍼스 0건이라 (`hwpx.oxml.history_part` 모듈 독스트링 참조) 상세 필드는 실 문서로 검증되지 않았다.
- `doc.parts.master_pages` (읽기) → `tuple[MasterPage, ...]` — 매니페스트가 선언한 바탕쪽 파트들. `.to_model()`로 `MasterPage`를 얻는다. 실코퍼스 1파일 역설계 기반(`hwpx.oxml.master_page` 모듈 독스트링 참조) — 스키마 문서의 루트 네임스페이스는 실 산출물과 다르다.
- `doc.parts.metadata` (읽기) → `DocumentMetadata | None` — `Contents/content.hpf`의 `opf:metadata` 스냅샷(제목·작성자· 주제·키워드·작성일·수정일 등). 실코퍼스 67파일 전수 역설계 기반 (`hwpx.oxml.document_metadata` 모듈 독스트링 참조).
- `doc.parts.remove_license_mark()` → `bool` — `hh:docOption/hh:licensemark`를 지운다. 실제로 지웠으면 True.
- `doc.parts.remove_master_page(master_page_id)` — 어느 절도 참조하지 않는 바탕쪽(id 나 `MasterPage`)을 문서에서 지운다.
- `doc.parts.set_begin_numbers(*, page=..., footnote=..., endnote=..., picture=..., table=..., equation=...)` — 문서 전체의 시작 번호를 바꾼다. 주지 않은 값은 그대로 둔다(1..65535).
- `doc.parts.set_document_metadata(*, title=..., creator=..., subject=..., keyword=..., created_date=..., modified_date=..., description=..., lastsaveby=..., date=...)` — `opf:metadata`의 제목/만든 사람/주제/키워드/만든 날짜/고친 날짜/설명/마지막 저장한 사람/사람이 읽는 날짜를 쓴다 — 생략(`None`)한 칸은 그대로 두고, `""`를 주면 그 칸을 비운다 (요소와 `content="text"`는 남는다). `language`는 쓰지 않는다.
- `doc.parts.set_document_options(*, target_program=..., layout_compatibility=..., link_path=..., page_inherit=..., footnote_inherit=..., license_type=..., license_flag=..., license_lang=...)` → `DocumentOptions` — 문서 옵션·호환 설정을 바꾸고, 바꾼 뒤의 `document_options` 를 돌려준다.
- `doc.parts.set_paragraph_auto_spacing(para_pr_id_ref, *, e_asian_eng=..., e_asian_num=...)` — *para_pr_id_ref*가 가리키는 `hh:paraPr`의 `hh:autoSpacing`(한글·영문/ 숫자 자동 간격)을 설정. `_apply_paragraph_margins`/ `_apply_paragraph_line_spacing`과 같은 자손-순회 관용구를 쓰지만, margin/lineSpac…
- `doc.parts.settings` (읽기) → `HwpxOxmlSettings | None` — 패키지의 `settings.xml` 파트(`ha:HWPApplicationSetting` — 커서 위치·인쇄 설정 등). 읽기 전용: `.to_model()`로 `ApplicationSettings` 를 얻는다.
- `doc.parts.version` (읽기) → `Version | None` — 패키지의 `version.xml` 파트. 라이브러리 버전이 아니다. `.to_model()`로 `HcfVersion`을 얻는다. 실코퍼스 47/47 전수 역설계 기반(`hwpx.oxml.version_part` 모듈 독스트링 참조).

(index-model)=
## 문서 모델

문단·런·표처럼 문서 안의 것이다. `doc.paragraphs`, `doc.tables[0]`, `table.cell(0, 0)`, `paragraph.runs` 처럼 문서에서 얻는다. 형식 이름은 `from hwpx.model import Paragraph` 로 가져온다.

### `hwpx.model.Document`

Aggregates the XML parts that make up an HWPX document.

- `Document.add_paragraph(text=..., *, section=..., para_pr_id_ref=..., style=..., char_pr_id_ref=..., include_run=..., inherit_style=...)` → `Paragraph` — Append a new paragraph to the requested section (an index or a section; `None`: the last) and return it, as `HwpxOxmlSection.add_paragraph` makes it (`style` is a name, a…
- `Document.add_section(*, after=...)` → `Section` — Append a new empty section to the document.
- `Document.clear_layout_cache(*, stale_only=...)` → `int` — Remove the line layout caches of every section and master page; return how many.
- `Document.copy_paragraph_range(start, end, *, section=...)` → `tuple[Element, ...]` — Deep copies of the paragraph elements *start* to *end* (both included) of a section.
- `Document.headers` (읽기) → `tuple[HeaderPart, ...]` — The document's header parts (`Contents/header.xml`).
- `Document.histories` (읽기) → `tuple[History, ...]` — The document's history parts.
- `Document.insert_paragraphs(index, paragraphs, *, section=...)` → `tuple[Paragraph, ...]` — Insert copies of *paragraphs* into the requested section; return the inserted paragraphs.
- `Document.master_pages` (읽기) → `tuple[MasterPage, ...]` — The document's master page parts, in manifest order.
- `Document.paragraphs` (읽기) → `tuple[Paragraph, ...]` — The body paragraphs of every section, in document order.
- `Document.remove_paragraph(paragraph, *, section=...)` — Remove *paragraph* from the document.
- `Document.remove_section(section)` — Remove a section from the document.
- `Document.sections` (읽기) → `tuple[Section, ...]` — The document's sections (`Contents/sectionN.xml`), in order.
- `Document.version` (읽기) → `Version | None` — The package's `version.xml` part, or `None` when it has none.

### `hwpx.model.DrawText`

Live view of a shape's `hp:drawText` — text drawn inside the shape.

- `DrawText.add_paragraph(text=..., *, style=..., para_pr_id_ref=..., char_pr_id_ref=...)` → `Paragraph` — Append a paragraph holding *text* to the text box and return it. *style* (a name, an id or a `Style`) also gives it that style's paragraph and character shapes unless the…
- `DrawText.editable` (읽기) → `bool` — Whether the text box's `editable` attribute is on.
- `DrawText.name` (읽기) → `str` — The text box's name. Hancom takes a named text box for a field (`doc.fields.text_boxes`).
- `DrawText.paragraphs` (읽기) → `tuple[Paragraph, ...]` — The paragraphs inside the text box.
- `DrawText.text` (읽기) → `str` — The text inside the text box: its paragraphs joined with `" "`.
- `DrawText.text_margin` (읽기) → `dict[str, int] | None` — The text box's inner margins in HWPUNIT (`left`, `right`, `top`, `bottom`), or `None` when it has no `hp:textMargin`.

### `hwpx.model.Equation`

An equation (`hp:equation`): its script in Hancom's equation language and the box it is drawn in.

- `Equation.attributes` (읽기) → `dict[str, str]` — Return a copy of the element attributes (one of them: `obj.attributes.get(name)`).
- `Equation.base_line` (읽기) → `int | None` — Where the base line sits, in per cent of the height from the top (`baseLine`).
- `Equation.box_height` (읽기) → `int` — The height of the box the object takes in its paragraph (`hp:sz`, HWPUNIT; read only).
- `Equation.box_width` (읽기) → `int` — The width of the box the object takes in its paragraph (`hp:sz`, HWPUNIT; read only): a turned object's box is the box around it as turned. Unturned, it is `width`.
- `Equation.caption` (읽기) → `Caption | None` — This object's `hp:caption`, or `None` if it doesn't have one.
- `Equation.copy_to(paragraph, *, offset=...)` → `_Placed` — Put a copy of this object into *paragraph* at *offset* (`None`: the end) and return it.
- `Equation.description` (읽기·쓰기) → `str` — The object's description (`hp:shapeComment`), the text Hancom gives as its alternative text; `""` when it has none.
- `Equation.flip_horizontal` (읽기·쓰기) → `bool` — Whether the object is flipped left-right (`hp:flip/@horizontal`, Hancom's 좌우 대칭).
- `Equation.flip_vertical` (읽기·쓰기) → `bool` — Whether the object is flipped up-down (`hp:flip/@vertical`, Hancom's 상하 대칭).
- `Equation.font` (읽기·쓰기) → `str | None` — The equation font (`font`), e.g. `HancomEQN`. Setting it takes a non-empty font name (`shape-equation-font-empty`);
- `Equation.font_size` (읽기·쓰기) → `float` — The equation's font size in points (`baseUnit` / 100); 10.0 (the schema's) when not given.
- `Equation.height` (읽기) → `int` — The object's own height as drawn, before it is turned (HWPUNIT); see `width`.
- `Equation.locked` (읽기) → `bool` — Whether the object is locked (`lock`, Hancom's 개체 보호하기): it cannot be selected, moved or resized in Hancom. Read only.
- `Equation.move_to(paragraph, *, offset=..., keep_order=...)` — Move this object into *paragraph* at character *offset* (`None`: the end), as cutting and pasting it in Hancom does.
- `Equation.numbering_type` (읽기·쓰기) → `str` — Which caption numbering the object counts in (`numberingType`): `"PICTURE"`, `"TABLE"`, `"EQUATION"` or `"NONE"` (the schema default, also when not given).
- `Equation.offset` (읽기) → `int | None` — Where it stands in its paragraph's text: the number of characters before it, counted as `paragraph.text` counts (`None` when it is in no run of a paragraph).
- `Equation.out_margins` (읽기) → `CellMargins` — The room kept between the object and the text around it (`hp:outMargin`), in HWPUNIT, as `hwpx.objects.CellMargins` (`table.out_margins`'s type); zeros when it has none.
- `Equation.position` (읽기) → `ObjectPosition` — Where the object sits (`hwpx.objects.ObjectPosition`): as a character or floating, how text goes around it, its frames, alignment and offsets.
- `Equation.remove(*, remove_orphaned=...)` — Take this object out of its paragraph, as Hancom deletes it, the way `table.remove()` does.
- `Equation.resize(width=..., height=...)` — Draw the object *width* x *height* (HWPUNIT, its own size -- `width`, `height`); give one alone to keep the aspect ratio. Its own size again changes nothing.
- `Equation.rotation` (읽기·쓰기) → `int` — The angle the object is turned by, in degrees clockwise (`hp:rotationInfo/@angle`); 0 when it has none.
- `Equation.script` (읽기·쓰기) → `str` — The equation's script (`hp:script`), e.g. `{a} over {b}`.
- `Equation.section` (읽기) → `Section | None` — The section (`hwpx.model.Section`) whose part holds *obj* -- a picture, equation, shape or table, also one in a table cell, a text box, a header or footer, a footnote or…
- `Equation.set_attribute(name, value)` — Update or remove attribute *name* and mark the paragraph dirty.
- `Equation.set_out_margins(*, left=..., right=..., top=..., bottom=...)` → `CellMargins` — Set the object's outer margins (`hp:outMargin`) and return them, as `table.set_out_margins` sets a table's.
- `Equation.set_position(*, treat_as_char=..., text_wrap=..., horizontal_offset=..., vertical_offset=..., horizontal_relative_to=..., vertical_relative_to=..., horizontal_alignment=..., vertical_alignment=..., flow_with_text=..., allow_overlap=...)` — Place an object (equation, picture, OLE, text art...): as a character in the line or floating, how the text goes around it, and where it floats.
- `Equation.tag` (읽기) → `str` — Return the fully qualified XML tag for the inline object.
- `Equation.width` (읽기) → `int` — The object's own width as drawn, before it is turned (HWPUNIT) -- the size `resize` takes, see `shape_position.own_size`; unturned, the width of `hp:sz` (`box_width`).
- `Equation.z_order` (읽기·쓰기) → `int` — The object's `zOrder`: objects with a higher one are drawn over those with a lower one.

### `hwpx.model.HeaderFooter`

Wraps a `<hp:header>` or `<hp:footer>` element.

- `HeaderFooter.add_page_number_field(*, paragraph=..., format=..., position=..., format_type=..., control=...)` → `InlineObject` — Append an automatic page number (`hp:autoNum numType="PAGE"`).
- `HeaderFooter.add_paragraph(text=..., *, style=..., para_pr_id_ref=..., char_pr_id_ref=...)` → `Paragraph` — Append a paragraph (with *text*, if given) and return it as a paragraph object.
- `HeaderFooter.add_run(text, *, paragraph=..., bold=..., italic=..., underline=..., color=..., font=..., size=..., highlight=..., strike=...)` → `Run` — Append a text run to a header/footer paragraph and return it as a run object.
- `HeaderFooter.clear_content()` — Remove existing rich/plain content while keeping header/footer linkage.
- `HeaderFooter.id` (읽기·쓰기) → `str | None` — Return the identifier assigned to the header/footer element.
- `HeaderFooter.kind` (읽기) → `str` — `"header"` or `"footer"`.
- `HeaderFooter.page_type` (읽기·쓰기) → `str` — The pages this header/footer is drawn on (`applyPageType`): `BOTH`, `EVEN`, `ODD`, `FIRST` or `LAST`, the name `doc.page.set_header(page_type=...)` uses.
- `HeaderFooter.set_content(content)` — Replace header/footer content with paragraph/run/page-number specs.
- `HeaderFooter.set_simple_text_preserving(value)` — Edit one existing simple story without rebuilding its structure.
- `HeaderFooter.text` (읽기·쓰기) → `str` — Return the concatenated text content of the header/footer.

### `hwpx.model.HeaderPart`

Represents a header XML part.

- `HeaderPart.border_fill(border_fill_id_ref)` → `BorderFillInfo | None` — One `hh:borderFill` read as a value (`hwpx.objects.BorderFillInfo`: its four sides, diagonal and solid fill), `doc.styles.border_fill`'s; `None` for an unknown id.
- `HeaderPart.border_fills` (읽기) → `dict[str, BorderFillInfo]` — Every `hh:borderFill`, by id (as written and as a plain number), as the `hwpx.objects.BorderFillInfo` `border_fill` reads.
- `HeaderPart.bullet(bullet_id_ref)` → `Bullet | None` — The bullet definition (`hh:bullet`) whose id is the one given, or `None` when there is none (also for `None` or an empty id).
- `HeaderPart.bullets` (읽기) → `dict[str, Bullet]` — The header's bullet definitions (`hh:bullet`), keyed by id; empty when the header has none.
- `HeaderPart.memo_shape(memo_shape_id_ref)` → `MemoShape | None` — The memo shape (`hh:memoPr`) whose id is the one given, or `None` when there is none (also for `None` or an empty id).
- `HeaderPart.memo_shapes` (읽기) → `dict[str, MemoShape]` — The header's memo shapes (`hh:memoPr`), keyed by id; empty when the header has none.
- `HeaderPart.paragraph_properties` (읽기) → `dict[str, ParagraphProperty]` — The header's paragraph shapes (`hh:paraPr`), keyed by id; empty when the header has none.
- `HeaderPart.paragraph_property(para_pr_id_ref)` → `ParagraphProperty | None` — The paragraph shape (`hh:paraPr`) whose id is the one given, or `None` when there is none (also for `None` or an empty id).
- `HeaderPart.style(style_id_ref)` → `Style | None` — The style (`hh:style`) whose id is the one given, or `None` when there is none (also for `None` or an empty id).
- `HeaderPart.styles` (읽기) → `dict[str, Style]` — The header's styles (`hh:style`), keyed by id; empty when the header has none.
- `HeaderPart.track_change(change_id_ref)` → `TrackChange | None` — The tracked change record (`hh:trackChange`) whose id is the one given, or `None` when there is none (also for `None` or an empty id).
- `HeaderPart.track_change_author(author_id_ref)` → `TrackChangeAuthor | None` — The tracked change author (`hh:trackChangeAuthor`) whose id is the one given, or `None` when there is none (also for `None` or an empty id).
- `HeaderPart.track_change_authors` (읽기) → `dict[str, TrackChangeAuthor]` — The header's tracked change authors (`hh:trackChangeAuthor`), keyed by id; empty when the header has none.
- `HeaderPart.track_changes` (읽기) → `dict[str, TrackChange]` — The header's tracked change records (`hh:trackChange`), keyed by id; empty when the header has none.

### `hwpx.model.History`

Represents a document history part.

### `hwpx.model.InlineObject`

A placed object in a paragraph (picture, equation, chart, OLE, form control...): its attributes, placement (`hwpx.oxml.shape_position.ObjectPlacement`), size and caption.

- `InlineObject.attributes` (읽기) → `dict[str, str]` — Return a copy of the element attributes (one of them: `obj.attributes.get(name)`).
- `InlineObject.box_height` (읽기) → `int` — The height of the box the object takes in its paragraph (`hp:sz`, HWPUNIT; read only).
- `InlineObject.box_width` (읽기) → `int` — The width of the box the object takes in its paragraph (`hp:sz`, HWPUNIT; read only): a turned object's box is the box around it as turned. Unturned, it is `width`.
- `InlineObject.caption` (읽기) → `Caption | None` — This object's `hp:caption`, or `None` if it doesn't have one.
- `InlineObject.copy_to(paragraph, *, offset=...)` → `_Placed` — Put a copy of this object into *paragraph* at *offset* (`None`: the end) and return it.
- `InlineObject.description` (읽기·쓰기) → `str` — The object's description (`hp:shapeComment`), the text Hancom gives as its alternative text; `""` when it has none.
- `InlineObject.flip_horizontal` (읽기·쓰기) → `bool` — Whether the object is flipped left-right (`hp:flip/@horizontal`, Hancom's 좌우 대칭).
- `InlineObject.flip_vertical` (읽기·쓰기) → `bool` — Whether the object is flipped up-down (`hp:flip/@vertical`, Hancom's 상하 대칭).
- `InlineObject.height` (읽기) → `int` — The object's own height as drawn, before it is turned (HWPUNIT); see `width`.
- `InlineObject.locked` (읽기) → `bool` — Whether the object is locked (`lock`, Hancom's 개체 보호하기): it cannot be selected, moved or resized in Hancom. Read only.
- `InlineObject.move_to(paragraph, *, offset=..., keep_order=...)` — Move this object into *paragraph* at character *offset* (`None`: the end), as cutting and pasting it in Hancom does.
- `InlineObject.numbering_type` (읽기·쓰기) → `str` — Which caption numbering the object counts in (`numberingType`): `"PICTURE"`, `"TABLE"`, `"EQUATION"` or `"NONE"` (the schema default, also when not given).
- `InlineObject.offset` (읽기) → `int | None` — Where it stands in its paragraph's text: the number of characters before it, counted as `paragraph.text` counts (`None` when it is in no run of a paragraph).
- `InlineObject.out_margins` (읽기) → `CellMargins` — The room kept between the object and the text around it (`hp:outMargin`), in HWPUNIT, as `hwpx.objects.CellMargins` (`table.out_margins`'s type); zeros when it has none.
- `InlineObject.position` (읽기) → `ObjectPosition` — Where the object sits (`hwpx.objects.ObjectPosition`): as a character or floating, how text goes around it, its frames, alignment and offsets.
- `InlineObject.remove(*, remove_orphaned=...)` — Take this object out of its paragraph, as Hancom deletes it, the way `table.remove()` does.
- `InlineObject.resize(width=..., height=...)` — Draw the object *width* x *height* (HWPUNIT, its own size -- `width`, `height`); give one alone to keep the aspect ratio. Its own size again changes nothing.
- `InlineObject.rotation` (읽기·쓰기) → `int` — The angle the object is turned by, in degrees clockwise (`hp:rotationInfo/@angle`); 0 when it has none.
- `InlineObject.section` (읽기) → `Section | None` — The section (`hwpx.model.Section`) whose part holds *obj* -- a picture, equation, shape or table, also one in a table cell, a text box, a header or footer, a footnote or…
- `InlineObject.set_attribute(name, value)` — Update or remove attribute *name* and mark the paragraph dirty.
- `InlineObject.set_out_margins(*, left=..., right=..., top=..., bottom=...)` → `CellMargins` — Set the object's outer margins (`hp:outMargin`) and return them, as `table.set_out_margins` sets a table's.
- `InlineObject.set_position(*, treat_as_char=..., text_wrap=..., horizontal_offset=..., vertical_offset=..., horizontal_relative_to=..., vertical_relative_to=..., horizontal_alignment=..., vertical_alignment=..., flow_with_text=..., allow_overlap=...)` — Place an object (equation, picture, OLE, text art...): as a character in the line or floating, how the text goes around it, and where it floats.
- `InlineObject.tag` (읽기) → `str` — Return the fully qualified XML tag for the inline object.
- `InlineObject.width` (읽기) → `int` — The object's own width as drawn, before it is turned (HWPUNIT) -- the size `resize` takes, see `shape_position.own_size`; unturned, the width of `hp:sz` (`box_width`).
- `InlineObject.z_order` (읽기·쓰기) → `int` — The object's `zOrder`: objects with a higher one are drawn over those with a lower one.

### `hwpx.model.MasterPage`

Represents a master page part in the package.

- `MasterPage.add_paragraph(text=..., *, style=..., para_pr_id_ref=..., char_pr_id_ref=...)` → `Paragraph` — Append a paragraph (with *text*) to the master page and return it.
- `MasterPage.id` (읽기) → `str | None` — The id sections link with (`hp:masterPage/@idRef`, `doc.page.master_page_refs()`).
- `MasterPage.page_type` (읽기) → `str | None` — The pages it is drawn on: `BOTH`, `EVEN`, `ODD`, `LAST_PAGE` or `OPTIONAL_PAGE`.
- `MasterPage.paragraphs` (읽기) → `tuple[Paragraph, ...]` — The master page's paragraphs as paragraph objects (tables, pictures and shapes on it are reached through them, as in the body). Edits are saved.
- `MasterPage.text` (읽기) → `str` — The master page's paragraph texts, one line each.

### `hwpx.model.Memo`

Represents a memo entry contained within a memo group.

- `Memo.attributes` (읽기) → `dict[str, str]` — A copy of the memo element's XML attributes.
- `Memo.copy_to(section, *, index=...)` → `Memo` — Put a copy of this memo into the memo group of *section* (a section of the same document or its index) as its memo number *index* (`None`: the last) and return it.
- `Memo.id` (읽기·쓰기) → `str | None` — The memo's `id` attribute, or `None`.
- `Memo.move_to(section, *, index=...)` — Move this memo into the memo group of *section* (a section of the same document or its index), to be its memo number *index* there (`0 <= index <=` the memos it already h…
- `Memo.paragraphs` (읽기) → `tuple[Paragraph, ...]` — The memo's paragraphs (its text), in order.
- `Memo.remove()` — Remove the memo and the MEMO field anchoring it (the field's two controls; the text it spans stays).
- `Memo.set_attribute(name, value)` — Set one XML attribute of the memo element; `None` removes it.
- `Memo.set_text(value, *, char_pr_id_ref=...)` — Replace the memo's text; *char_pr_id_ref* names the character shape for it (the memo's present one when left out).
- `Memo.text` (읽기·쓰기) → `str` — The memo's text: its paragraphs joined with `" "`. Assigning replaces it (see `set_text`).

### `hwpx.model.MemoGroup`

Wrapper providing access to `<hp:memogroup>` containers.

- `MemoGroup.add_memo(text=..., *, memo_id=..., char_pr_id_ref=..., attributes=...)` → `Memo` — Add a memo not anchored yet (`doc.notes.attach` anchors it, moving it into its MEMO field). A memo's shape is its section's: `section.properties.memo_shape_id_ref`.
- `MemoGroup.memos` (읽기) → `tuple[Memo, ...]` — The memos of this `hp:memogroup`, in order.

### `hwpx.model.Note`

Wraps a `<hp:footNote>` or `<hp:endNote>` element.

- `Note.add_hyperlink(url, display_text, *, char_pr_id_ref=..., field_char_pr_id_ref=...)` → `Hyperlink` — Append a hyperlink to the note body paragraph and return it, as `paragraph.hyperlinks` reads it (`body_paragraph.add_hyperlink`, which gives the link since 7.0).
- `Note.add_paragraph(text=..., *, char_pr_id_ref=..., style=..., para_pr_id_ref=...)` → `Paragraph` — Add a paragraph holding *text* at the end of the note and return it.
- `Note.add_run(text=..., *, char_pr_id_ref=..., bold=..., italic=..., underline=..., color=..., font=..., size=..., highlight=..., strike=..., attributes=...)` → `Run` — Append a run to the note body paragraph (delegates to body_paragraph.add_run).
- `Note.body_paragraph` (읽기) → `Paragraph` — Return the note's body `<hp:p>` wrapped as `HwpxOxmlParagraph`.
- `Note.copy_to(paragraph, *, offset=...)` → `Note` — Put a copy of the note (a new `instId`) at character *offset* of *paragraph*, as `move_to` moves one, and return it.
- `Note.inst_id` (읽기) → `str | None` — The note's instance id (`instId`), which a cross reference points at; `None` when the note has none.
- `Note.kind` (읽기) → `str` — Return `'footNote'` or `'endNote'`.
- `Note.move_to(paragraph, *, offset=...)` — Move the note's mark to character *offset* of *paragraph* (`None`: its end), a paragraph of the same document: after the controls already there, before the character, as…
- `Note.number` (읽기) → `int` — The note's number as Hancom counts it: each kind on its own, from 1, in document order, restarting where a section or an `hp:newNum` control says.
- `Note.offset` (읽기) → `int | None` — Where it stands in its paragraph's text: the number of characters before it, counted as `paragraph.text` counts (`None` when it is in no run of a paragraph).
- `Note.paragraphs` (읽기) → `tuple[Paragraph, ...]` — The note's own paragraphs, its text (the first starts with the note's number).
- `Note.remove()` — Remove the note: its mark in the text and its content go together.
- `Note.text` (읽기·쓰기) → `str` — Return the note body text, one line per paragraph of the note.

### `hwpx.model.Paragraph`

Lightweight wrapper around an `<hp:p>` element.

- `Paragraph.add_auto_number(kind=..., *, offset=..., format_type=...)` → `AutoNumber` — Insert an automatic page number -- `kind="PAGE"` (쪽 번호) or `kind="TOTAL_PAGE"` (전체 쪽 수) -- and return it as the `hwpx.objects.AutoNumber` `doc.page.auto_numbers()` reads.
- `Paragraph.add_bookmark(name, *, run_attributes=..., char_pr_id_ref=..., offset=...)` → `Bookmark` — Insert a bookmark marker `<hp:ctrl><hp:bookmark name="..."/></hp:ctrl>` and return it as the `hwpx.objects.Bookmark` `doc.refs.bookmarks` reads (`kind="point"`).
- `Paragraph.add_chart(chart_id_ref, *, treat_as_char=..., char_pr_id_ref=..., run_attributes=..., width=..., height=...)` → `InlineObject` — Insert a native `<hp:chart>` anchor referencing a chartML part.
- `Paragraph.add_check_box(caption, *, checked=..., name=..., width=..., height=..., char_pr_id_ref=...)` → `CheckBox` — Insert a check-box form object (체크박스) at the end of this paragraph and return it as the `hwpx.objects.CheckBox` `doc.fields.check_boxes` reads.
- `Paragraph.add_ellipse(width=..., height=..., *, line_color=..., line_width_mm=..., fill_color=..., treat_as_char=..., run_attributes=..., char_pr_id_ref=..., original_size=...)` → `Shape` — Insert a spec-compliant `<hp:ellipse>` drawing shape.
- `Paragraph.add_endnote(text, *, run_attributes=..., char_pr_id_ref=..., offset=...)` → `Note` — Insert an endnote at the end of this paragraph (*offset*: at that character).
- `Paragraph.add_equation(script, *, font_size=..., char_pr_id_ref=..., run_attributes=..., font=..., width=..., height=..., base_line=...)` → `Equation` — Insert an inline `<hp:equation>` carrying an EqEdit *script*.
- `Paragraph.add_footnote(text, *, run_attributes=..., char_pr_id_ref=..., offset=...)` → `Note` — Insert a footnote at the end of this paragraph (*offset*: at that character).
- `Paragraph.add_form_field(name, *, prompt=..., memo=..., editable=..., prompt_char_pr_id_ref=..., char_pr_id_ref=..., start=..., end=...)` → `FormField` — Insert a click-here (누름틀) form field at the end of this paragraph and return it as the `hwpx.objects.FormField` `doc.fields.all` reads.
- `Paragraph.add_highlight(*, color, match=..., start=..., end=...)` → `Highlight` — Wrap the first occurrence of *match* -- or characters `[start, end)` of `paragraph.text` -- in `hp:markpenBegin`/`markpenEnd` and return it as the `hwpx.objects.Highlight…
- `Paragraph.add_hyperlink(url, display_text, *, char_pr_id_ref=..., field_char_pr_id_ref=...)` → `Hyperlink` — Insert a hyperlink spanning three runs: fieldBegin, text, fieldEnd.
- `Paragraph.add_line(start_x=..., start_y=..., end_x=..., end_y=..., *, line_color=..., line_width_mm=..., treat_as_char=..., run_attributes=..., char_pr_id_ref=...)` → `Shape` — Insert a spec-compliant `<hp:line>` drawing shape.
- `Paragraph.add_number_restart(*, number=..., kind=..., run_attributes=..., char_pr_id_ref=...)` → `NumberRestart` — Insert `<hp:ctrl><hp:newNum num="..." numType="..."/></hp:ctrl>` and return it as the `hwpx.objects.NumberRestart` `doc.page.number_restarts` reads.
- `Paragraph.add_page_hiding(*, header=..., footer=..., master_page=..., border=..., fill=..., page_num=..., run_attributes=..., char_pr_id_ref=...)` → `PageHiding` — Insert `<hp:ctrl><hp:pageHiding .../></hp:ctrl>` and return it as the `hwpx.objects.PageHiding` `doc.page.page_hidings` reads.
- `Paragraph.add_picture(item_id, *, width=..., height=..., keep_aspect=..., alignment=..., treat_as_char=..., pos_overrides=..., text_wrap=..., brightness=..., contrast=..., effect=..., alpha=..., line_color=..., line_width_mm=..., crop=..., shadow=..., glow=..., soft_edge=..., reflection=..., run_attributes=..., char_pr_id_ref=...)` → `Picture` — Insert a corpus-shaped `<hp:pic>` showing the embedded image *item_id* (the `hwpx.objects.BinaryItem` `doc.media.add_image` returns, or its id) at the end of this paragra…
- `Paragraph.add_rectangle(width=..., height=..., *, ratio=..., line_color=..., line_width_mm=..., fill_color=..., treat_as_char=..., run_attributes=..., char_pr_id_ref=..., original_size=...)` → `Shape` — Insert a spec-compliant `<hp:rect>` drawing shape.
- `Paragraph.add_run(text=..., *, char_pr_id_ref=..., bold=..., italic=..., underline=..., color=..., font=..., size=..., highlight=..., strike=..., attributes=..., expand_special_characters=..., tab_widths=...)` → `Run` — Append a new run to the paragraph and return its wrapper.
- `Paragraph.add_table(rows, cols, *, width=..., height=..., border_fill_id_ref=..., run_attributes=..., char_pr_id_ref=..., in_margins=..., treat_as_char=..., page_split=..., header_rows=...)` → `Table` — Add a *rows* x *cols* table at the end of this paragraph and return it.
- `Paragraph.alignment` (읽기·쓰기) → `Alignment | None` — The horizontal alignment (`hwpx.objects.Alignment`, also a `str`).
- `Paragraph.available_width` (읽기) → `int | None` — The width this paragraph's content can use, in HWPUNIT, before its own margins.
- `Paragraph.bookmarks` (읽기) → `tuple[Bookmark, ...]` — The bookmarks that start in this paragraph, in order, as `hwpx.objects.Bookmark` (`bookmark.name`), the values `doc.refs.bookmarks` gives.
- `Paragraph.char_pr_id_ref` (읽기·쓰기) → `str | None` — Return the shared character property reference across runs.
- `Paragraph.clear_content(*, keep_headers=..., on_control_content=...)` → `ClearBodyReport` — Empty this paragraph of its body content -- text, tables, pictures, notes, bookmarks, fields -- and keep its section settings: `hp:secPr` with the page-level controls bes…
- `Paragraph.clear_layout_cache()` → `int` — Drop this paragraph's line layout cache (`hp:linesegarray`) so Hancom lays it out again.
- `Paragraph.clear_text()` — Remove all text content while preserving styles and non-text elements.
- `Paragraph.column_break` (읽기·쓰기) → `bool` — Whether this paragraph forces a column break before it starts (Hancom's Ctrl+Shift+Enter, as `page_break` is its Ctrl+Enter); settable.
- `Paragraph.composed_characters` (읽기) → `tuple[ComposedCharacter, ...]` — The 글자 겹치기 of the paragraph's own runs, as `hwpx.objects.ComposedCharacter` views.
- `Paragraph.copy_range(start, end, *, to, offset=...)` → `tuple[int, int]` — Put a copy of the characters `[start, end)` -- with the controls and objects strictly inside -- into the paragraph *to* at its character *offset* (`None`: its end), and r…
- `Paragraph.copy_to(paragraph, *, before=...)` → `Paragraph` — Put a copy of this paragraph right after *paragraph* (`before=True`: before it) and return it.
- `Paragraph.delete_range(start, end, *, objects=...)` — Take the characters `[start, end)` out: text, tabs, line breaks, special spaces, and the highlight and other marks inside. Runs left empty go;
- `Paragraph.endnotes` (읽기) → `tuple[Note, ...]` — The endnotes this paragraph holds (not those in its tables or boxes), in order.
- `Paragraph.equations` (읽기) → `tuple[Equation, ...]` — The equations this paragraph's runs hold, in order.
- `Paragraph.first_line_indent_mm` (읽기·쓰기) → `float | None` — 첫 줄 들여쓰기 in mm; negative is 내어쓰기 (a hanging indent).
- `Paragraph.footnotes` (읽기) → `tuple[Note, ...]` — The footnotes this paragraph holds (not those in its tables or boxes), in order.
- `Paragraph.format_range(start, end, **changes)` → `tuple[Run, ...]` — Give the characters `[start, end)` the character *changes* and return their runs.
- `Paragraph.hyperlinks` (읽기) → `tuple[Hyperlink, ...]` — The hyperlinks that start in this paragraph, as `hwpx.objects.Hyperlink`.
- `Paragraph.id` (읽기) → `str | None` — The paragraph's id as written (`hp:p/@id`); `None` when it has none.
- `Paragraph.indent_left_mm` (읽기·쓰기) → `float | None` — 왼쪽 여백 in mm.
- `Paragraph.indent_right_mm` (읽기·쓰기) → `float | None` — 오른쪽 여백 in mm.
- `Paragraph.insert_after(text=...)` → `Paragraph` — Put a new paragraph right after this one (in its section, cell, header or footer) and return it.
- `Paragraph.insert_before(text=...)` → `Paragraph` — Put a new paragraph right before this one and return it, as `insert_after` does.
- `Paragraph.insert_text(offset, text, *, char_pr_id_ref=..., **format)` → `tuple[Run, ...]` — Put *text* at character *offset* (`0 <= offset <= len(paragraph.text)`) and return the runs holding it.
- `Paragraph.iter_objects(*, kinds=..., where=...)` → `Iterator[ObjectPlace]` — Every object inside this paragraph, at any depth, in document order, with where it sits.
- `Paragraph.iter_paragraphs(*, where=...)` → `Iterator[ParagraphPlace]` — Every paragraph inside this paragraph, at any depth, in document order, with where it sits.
- `Paragraph.keep_lines` (읽기·쓰기) → `bool | None` — 문단 보호 (the paragraph's lines kept on one page).
- `Paragraph.keep_with_next` (읽기·쓰기) → `bool | None` — 다음 문단과 함께.
- `Paragraph.line_segments` (읽기) → `tuple[LineSegment, ...]` — The paragraph's lines as they were last laid out and saved (`hp:linesegarray`), one `hwpx.objects.LineSegment` per line, top to bottom. Read only.
- `Paragraph.line_spacing` (읽기·쓰기) → `LineSpacing | None` — 줄 간격: `hwpx.objects.LineSpacing` (type and value). Set a number for a percentage (`p.line_spacing = 160`) or a `LineSpacing` (`LineSpacing("FIXED", 2000)`, HWPUNIT).
- `Paragraph.line_texts` (읽기) → `tuple[str, ...] | None` — The text of each line of `line_segments`, top to bottom: the part of `paragraph.text` whose characters Hancom laid out on that line when it last saved.
- `Paragraph.merge_with_next()` → `Paragraph` — Append the next sibling's runs without a separator and return this paragraph.
- `Paragraph.move_after(paragraph)` — Move this paragraph right after *paragraph* (a paragraph of the same document -- in the body, a cell, a text box, a note, a header or a footer -- or its index in `doc.par…
- `Paragraph.move_before(paragraph)` — Move this paragraph right before *paragraph*, as `move_after` does. In front of the first paragraph of a section it starts the section: the section's settings move to it.
- `Paragraph.move_range(start, end, *, to, offset=...)` → `tuple[int, int]` — Move the characters `[start, end)` -- with the controls and objects strictly inside -- into the paragraph *to* at its character *offset* (`None`: its end, counted before…
- `Paragraph.nested_text(*, where=...)` → `str` — This paragraph's text with the text of every paragraph inside it, in document order.
- `Paragraph.objects` (읽기) → `tuple[ParagraphObject, ...]` — Every object this paragraph's runs hold, in order: tables, pictures, equations, drawing shapes, charts, OLE objects and form controls.
- `Paragraph.outline_level` (읽기·쓰기) → `int` — The outline level 1..10 of an outline paragraph (개요), 0 for any other.
- `Paragraph.page_break` (읽기·쓰기) → `bool` — Whether a page break comes before this paragraph (`hp:p`'s own `pageBreak`, what Hancom writes for 쪽 나누기 Ctrl+Enter), beside `column_break`.
- `Paragraph.page_break_before` (읽기·쓰기) → `bool | None` — 문단 앞에서 항상 쪽 나눔 (the paragraph shape's `pageBreakBefore`).
- `Paragraph.para_pr_id_ref` (읽기·쓰기) → `str | None` — Return the paragraph property reference applied to this paragraph.
- `Paragraph.pictures` (읽기) → `tuple[Picture, ...]` — The pictures this paragraph's runs hold, in order (pictures in a group: `Shape.members`).
- `Paragraph.remove()` — Remove this paragraph from the section, table cell, header or footer holding it.
- `Paragraph.replace_range(start, end, text)` — Put *text* in place of the characters `[start, end)`, the runs staying as they are.
- `Paragraph.rubies` (읽기) → `tuple[Ruby, ...]` — The 덧말 of the paragraph's own runs, as `hwpx.objects.Ruby` views.
- `Paragraph.runs` (읽기) → `tuple[Run, ...]` — The runs contained in this paragraph, in order.
- `Paragraph.section` (`attribute`)
- `Paragraph.set_bullet(bullet, *, level=...)` — Give this paragraph bullet *bullet* at list *level* (1 to 10).
- `Paragraph.set_numbering(numbering, *, level=...)` — Number this paragraph with numbering *numbering* at *level* (1 to 10).
- `Paragraph.shapes` (읽기) → `tuple[Shape, ...]` — The drawing shapes embedded in this paragraph, in order.
- `Paragraph.spacing_after_pt` (읽기·쓰기) → `float | None` — 문단 아래 간격 in pt.
- `Paragraph.spacing_before_pt` (읽기·쓰기) → `float | None` — 문단 위 간격 in pt.
- `Paragraph.split_at(offset)` → `Paragraph` — Start a new paragraph at a character offset and return the right paragraph.
- `Paragraph.split_run(offset)` → `Run` — Make character *offset* (`0 < offset < len(paragraph.text)`) a run boundary and return the run that starts there.
- `Paragraph.style` (읽기·쓰기) → `Style | None` — The paragraph's style (`styleIDRef`), `None` without one; its name is `.name`.
- `Paragraph.style_id_ref` (읽기·쓰기) → `str | None` — Return the style reference applied to this paragraph.
- `Paragraph.tables` (읽기) → `tuple[Table, ...]` — The tables embedded within this paragraph, in order.
- `Paragraph.text` (읽기·쓰기) → `str` — Return the concatenated textual content of this paragraph.
- `Paragraph.widow_orphan` (읽기·쓰기) → `bool | None` — 외톨이줄 보호.

### `hwpx.model.Picture`

A picture (`hp:pic`): the image it shows, how much of it is cut away, and its size and placement.

- `Picture.alpha` (읽기) → `int` — Transparency, 0 opaque to 255 not drawn (`hc:img/@alpha`).
- `Picture.attributes` (읽기) → `dict[str, str]` — Return a copy of the element attributes (one of them: `obj.attributes.get(name)`).
- `Picture.box_height` (읽기) → `int` — The height of the box the object takes in its paragraph (`hp:sz`, HWPUNIT; read only).
- `Picture.box_width` (읽기) → `int` — The width of the box the object takes in its paragraph (`hp:sz`, HWPUNIT; read only): a turned object's box is the box around it as turned. Unturned, it is `width`.
- `Picture.brightness` (읽기) → `int` — Brightness the image is drawn with, -100..100 (`hc:img/@bright`).
- `Picture.caption` (읽기) → `Caption | None` — This object's `hp:caption`, or `None` if it doesn't have one.
- `Picture.contrast` (읽기) → `int` — Contrast the image is drawn with, -100..100 (`hc:img/@contrast`).
- `Picture.copy_to(paragraph, *, offset=...)` → `_Placed` — Put a copy of this object into *paragraph* at *offset* (`None`: the end) and return it.
- `Picture.crop` (읽기·쓰기) → `tuple[int, int, int, int]` — How much is cut from the image's left, top, right and bottom (`hp:imgClip`), in `original_size` units; `(0, 0, 0, 0)` when nothing is.
- `Picture.description` (읽기·쓰기) → `str` — The object's description (`hp:shapeComment`), the text Hancom gives as its alternative text; `""` when it has none.
- `Picture.effect` (읽기) → `str` — `REAL_PIC`, `GRAY_SCALE` or `BLACK_WHITE` (`hc:img/@effect`).
- `Picture.flip_horizontal` (읽기·쓰기) → `bool` — Whether the object is flipped left-right (`hp:flip/@horizontal`, Hancom's 좌우 대칭).
- `Picture.flip_vertical` (읽기·쓰기) → `bool` — Whether the object is flipped up-down (`hp:flip/@vertical`, Hancom's 상하 대칭).
- `Picture.glow` (읽기) → `PictureGlow | None` — The glow as a `PictureGlow`, or `None`.
- `Picture.height` (읽기) → `int` — The object's own height as drawn, before it is turned (HWPUNIT); see `width`.
- `Picture.item_id` (읽기) → `str | None` — The binary item the picture shows (`hc:img/@binaryItemIDRef`), as `doc.media.images` names it.
- `Picture.line_color` (읽기) → `str | None` — Border colour (`hp:lineShape/@color`); `None` without a border.
- `Picture.line_width_mm` (읽기) → `float | None` — Border width in mm (`hp:lineShape/@width`, read to a hundredth: 33 HWPUNIT is 0.12); `None` without a border.
- `Picture.locked` (읽기) → `bool` — Whether the object is locked (`lock`, Hancom's 개체 보호하기): it cannot be selected, moved or resized in Hancom. Read only.
- `Picture.move_to(paragraph, *, offset=..., keep_order=...)` — Move this object into *paragraph* at character *offset* (`None`: the end), as cutting and pasting it in Hancom does.
- `Picture.numbering_type` (읽기·쓰기) → `str` — Which caption numbering the object counts in (`numberingType`): `"PICTURE"`, `"TABLE"`, `"EQUATION"` or `"NONE"` (the schema default, also when not given).
- `Picture.offset` (읽기) → `int | None` — Where it stands in its paragraph's text: the number of characters before it, counted as `paragraph.text` counts (`None` when it is in no run of a paragraph).
- `Picture.original_size` (읽기) → `tuple[int, int] | None` — The whole image's size (`hp:imgDim`) the crop counts in; `None` when the picture has none.
- `Picture.out_margins` (읽기) → `CellMargins` — The room kept between the object and the text around it (`hp:outMargin`), in HWPUNIT, as `hwpx.objects.CellMargins` (`table.out_margins`'s type); zeros when it has none.
- `Picture.position` (읽기) → `ObjectPosition` — Where the object sits (`hwpx.objects.ObjectPosition`): as a character or floating, how text goes around it, its frames, alignment and offsets.
- `Picture.remove(*, remove_orphaned=...)` — Take this object out of its paragraph, as Hancom deletes it, the way `table.remove()` does.
- `Picture.resize(width=..., height=...)` — Draw the object *width* x *height* (HWPUNIT, its own size -- `width`, `height`); give one alone to keep the aspect ratio. Its own size again changes nothing.
- `Picture.rotation` (읽기·쓰기) → `int` — The angle the object is turned by, in degrees clockwise (`hp:rotationInfo/@angle`); 0 when it has none.
- `Picture.section` (읽기) → `Section | None` — The section (`hwpx.model.Section`) whose part holds *obj* -- a picture, equation, shape or table, also one in a table cell, a text box, a header or footer, a footnote or…
- `Picture.set_attribute(name, value)` — Update or remove attribute *name* and mark the paragraph dirty.
- `Picture.set_out_margins(*, left=..., right=..., top=..., bottom=...)` → `CellMargins` — Set the object's outer margins (`hp:outMargin`) and return them, as `table.set_out_margins` sets a table's.
- `Picture.set_position(*, treat_as_char=..., text_wrap=..., horizontal_offset=..., vertical_offset=..., horizontal_relative_to=..., vertical_relative_to=..., horizontal_alignment=..., vertical_alignment=..., flow_with_text=..., allow_overlap=...)` — Place an object (equation, picture, OLE, text art...): as a character in the line or floating, how the text goes around it, and where it floats.
- `Picture.shadow` (읽기) → `PictureShadow | None` — The shadow as a `PictureShadow`, or `None`.
- `Picture.tag` (읽기) → `str` — Return the fully qualified XML tag for the inline object.
- `Picture.width` (읽기) → `int` — The object's own width as drawn, before it is turned (HWPUNIT) -- the size `resize` takes, see `shape_position.own_size`; unturned, the width of `hp:sz` (`box_width`).
- `Picture.z_order` (읽기·쓰기) → `int` — The object's `zOrder`: objects with a higher one are drawn over those with a lower one.

### `hwpx.model.Run`

Lightweight wrapper around an `<hp:run>` element.

- `Run.bold` (읽기·쓰기) → `bool | None` — Whether the run's character shape is bold; `None` when the run has no character shape to read. Setting it gives the run a character shape that differs in this alone.
- `Run.char_pr_id_ref` (읽기·쓰기) → `str | None` — Return the character property reference applied to the run.
- `Run.color` (읽기·쓰기) → `str | None` — The text colour as stored (`"#000000"`).
- `Run.content` (읽기) → `tuple[InlineItem, ...]` — Everything this run holds, piece by piece, in the order the file writes it.
- `Run.content_kinds` (읽기) → `frozenset[str]` — What this run holds, judged from its direct children.
- `Run.font` (읽기·쓰기) → `str | None` — The face of the run's Hangul text. Setting it sets the face of every language (Hangul, Latin, Hanja, ...), as Hancom's representative font does;
- `Run.fonts` (읽기) → `LanguageFonts` — The face of the run's text in each language block, as a value: `run.fonts.latin`.
- `Run.has_text_element` (읽기) → `bool` — Whether the run has an `hp:t`, an empty one too (`run.content` gives no piece for an empty `hp:t`: it holds nothing).
- `Run.highlight` (읽기·쓰기) → `str | None` — The shade colour behind the text (`shadeColor`), `None` without one. Setting `None` takes it off.
- `Run.is_plain_text` (읽기) → `bool` — Whether the run holds text and nothing else: one or more `hp:t` and no control, object, mark, 덧말 or 글자 겹치기 -- in its `hp:t` only characters, tabs, line breaks, no-break a…
- `Run.italic` (읽기·쓰기) → `bool | None` — Whether the run's character shape is italic; `None` when the run has no character shape to read. Setting it gives the run a character shape that differs in this alone.
- `Run.letter_spacing` (읽기·쓰기) → `int | None` — 자간: the spacing between characters in percent of the size (Hangul's; a write sets every language's).
- `Run.ratio` (읽기·쓰기) → `int | None` — 장평: the width of the characters in percent (Hangul's; a write sets every language's).
- `Run.remove()` — Remove this run from its paragraph.
- `Run.replace_text(search, replacement, *, count=...)` → `int` — Replace `search` with `replacement` within `<hp:t>` nodes.
- `Run.set_font(face, *, lang=...)` — Use *face* for the languages *lang* (`"HANGUL"`, `"LATIN"`, ... or several; `None` for all seven). A face a language does not declare is declared there.
- `Run.set_format(**changes)` — Change several character formats of this run at once (one derived shape).
- `Run.size` (읽기·쓰기) → `float | None` — The character size in points (`10.0` for Hancom's default).
- `Run.strike` (읽기·쓰기) → `bool | None` — Whether the run is struck through.
- `Run.style` (읽기) → `RunStyle | None` — The character shape the run points at (`charPrIDRef`) as a `RunStyle`; `None` when the run names none or is not in a document.
- `Run.subscript` (읽기·쓰기) → `bool | None` — Whether the run is subscript (`hh:subscript`). Setting it `True` drops superscript.
- `Run.superscript` (읽기·쓰기) → `bool | None` — Whether the run is superscript (`hh:supscript`). Setting it `True` drops subscript.
- `Run.text` (읽기·쓰기) → `str` — The run's characters, counted as `paragraph.text` counts them: its `hp:t` texts (the tabs, line breaks and special spaces in them included) and a tab written as a child o…
- `Run.underline` (읽기·쓰기) → `bool | None` — Whether the run's character shape is underlined; `None` when the run has no character shape to read.

### `hwpx.model.Section`

Represents the contents of a section XML part.

- `Section.add_memo(text=..., *, memo_id=..., char_pr_id_ref=..., attributes=...)` → `Memo` — Add a memo with *text* to this section's memo group (made when there is none) and return it. This adds the memo alone;
- `Section.add_paragraph(text=..., *, para_pr_id_ref=..., style=..., char_pr_id_ref=..., include_run=..., inherit_style=...)` → `Paragraph` — Append a paragraph to this section and return it.
- `Section.blocks` (읽기) → `tuple[Paragraph | Table, ...]` — The section's paragraphs and the tables placed right in the section, in file order.
- `Section.clear_body(*, on_control_content=..., keep_headers=..., keep_column_changes=...)` → `ClearBodyReport` — Blank this section down to a template: keep its page setup, drop the body.
- `Section.clear_layout_cache(*, stale_only=...)` → `int` — Remove the line layout caches (`hp:linesegarray`) of this section and return how many.
- `Section.copy_paragraph_range(start, end)` → `tuple[Element, ...]` — Deep copies of the paragraph elements *start* to *end* (both included).
- `Section.insert_paragraphs(index, paragraphs)` → `tuple[Paragraph, ...]` — Insert copies of *paragraphs* at *index* and return the inserted paragraphs.
- `Section.memo_group` (읽기) → `MemoGroup | None` — The section's memo group (`hp:memogroup`), or `None` when the section has no memos.
- `Section.memos` (읽기) → `tuple[Memo, ...]` — The section's memos: those of its `hp:memogroup`, then those kept only in a MEMO field (Hancom's own form, with the memo's text in the field's `hp:subList`), in document…
- `Section.paragraphs` (읽기) → `tuple[Paragraph, ...]` — The section's body paragraphs, in order.
- `Section.properties` (읽기) → `SectionProperties` — Return a wrapper exposing section-level options.
- `Section.remove_paragraph(paragraph)` — Remove *paragraph* from this section.
- `Section.remove_paragraphs(paragraphs)` → `int` — Remove several paragraphs at once: each as `remove_paragraph` removes it, one after another in document order, with the notes numbered again once at the end instead of af…

### `hwpx.model.SectionProperties`

Provides convenient access to `<hp:secPr>` configuration.

- `SectionProperties.footer(page_type=...)` → `HeaderFooter | None` — The footer drawn on *page_type* pages (`BOTH`, `EVEN`, `ODD`, ...), or `None`.
- `SectionProperties.footers` (읽기) → `tuple[HeaderFooter, ...]` — The section's footers, one per page type it has (`doc.page.footers()`'s value).
- `SectionProperties.header(page_type=...)` → `HeaderFooter | None` — The header drawn on *page_type* pages (`BOTH`, `EVEN`, `ODD`, ...), or `None`.
- `SectionProperties.headers` (읽기) → `tuple[HeaderFooter, ...]` — The section's headers, one per page type it has (`doc.page.headers()`'s value).
- `SectionProperties.memo_shape_id_ref` (읽기·쓰기) → `str | None` — The memo shape (`hh:memoPr`) this section's memos are drawn with (`memoShapeIDRef`), `None` for Hancom's built-in one (`0`, or not written).
- `SectionProperties.outline_shape_id_ref` (읽기·쓰기) → `str | None` — The id of the numbering this section draws its outline numbers with (개요 번호 모양, `outlineShapeIDRef`) as written, `None` when the section names none.
- `SectionProperties.page_margins` (읽기) → `PageMargins` — The page margins as the file has them (`PageMargins`; `None` for one not known).
- `SectionProperties.page_size` (읽기) → `PageSize` — The page size as the file has it (`PageSize`; `None` for a size not written or not a number).
- `SectionProperties.remove_footer(page_type=...)` — Remove the footer of *page_type*; notes after the ones it held are numbered again.
- `SectionProperties.remove_header(page_type=...)` — Remove the header of *page_type*; notes after the ones it held are numbered again.
- `SectionProperties.remove_master_page_reference(master_page_id)` → `bool` — 이 절이 바탕쪽 *master_page_id* (id 나 `MasterPage`)를 쓰는 연결(`hp:masterPage/@idRef`)을 끊는다. 끊었으면 True.
- `SectionProperties.set_footer_content(content, page_type=...)` → `HeaderFooter` — Set the footer of *page_type* from *content*, a sequence of mappings describing its parts (see `doc.page.set_footer(content=...)`).
- `SectionProperties.set_footer_text(text, page_type=...)` → `HeaderFooter` — Set the footer of *page_type* (`"BOTH"`, `"EVEN"` or `"ODD"`) to plain *text*, making the footer when there is none.
- `SectionProperties.set_header_content(content, page_type=...)` → `HeaderFooter` — Set the header of *page_type* from *content*, a sequence of mappings describing its parts (see `doc.page.set_header(content=...)`).
- `SectionProperties.set_header_text(text, page_type=...)` → `HeaderFooter` — Set the header of *page_type* (`"BOTH"`, `"EVEN"` or `"ODD"`) to plain *text*, making the header when there is none.
- `SectionProperties.set_page_margins(*, left=..., right=..., top=..., bottom=..., header=..., footer=..., gutter=...)` — Set page margins in HWPUNIT (`left`, `right`, `top`, `bottom`, `header`, `footer`, `gutter`); an argument left `None` is not changed.
- `SectionProperties.set_page_size(*, width=..., height=..., orientation=..., gutter_type=...)` — Set the page size; `orientation` decides how Hancom draws the page.
- `SectionProperties.set_start_numbers(*, page_starts_on=..., page=..., picture=..., table=..., equation=...)` — Change where the section's counts start (`start_numbers`); a value left out stays. Numbers are 0..65535 (0: go on from the section before).
- `SectionProperties.start_numbers` (읽기) → `StartNumbers` — Where the section's counts start (`hp:startNum`): pages, pictures, tables and equations, and the kind of page the section starts on; 0 goes on from the section before.

### `hwpx.model.Shape`

Wrapper for a drawing shape element (`<hp:line>`, `<hp:rect>`, `<hp:ellipse>`, etc.).

- `Shape.attributes` (읽기) → `dict[str, str]` — A copy of the shape element's XML attributes.
- `Shape.box_height` (읽기) → `int` — The height of the box the shape takes in its paragraph (`hp:sz`, HWPUNIT; read only).
- `Shape.box_width` (읽기) → `int` — The width of the box the shape takes in its paragraph (`hp:sz`, HWPUNIT; read only): a turned shape's box is the box around it as turned. Unturned, it is `width`.
- `Shape.caption` (읽기) → `Caption | None` — This shape's `hp:caption`, or `None` if it doesn't have one.
- `Shape.copy_to(paragraph, *, offset=...)` → `_Placed` — Put a copy of this object into *paragraph* at *offset* (`None`: the end) and return it.
- `Shape.description` (읽기·쓰기) → `str` — The object's description (`hp:shapeComment`), the text Hancom gives as its alternative text; `""` when it has none.
- `Shape.draw_text` (읽기) → `DrawText | None` — Text drawn inside this shape (a text box), or `None` if none.
- `Shape.fill_color` (읽기) → `str | None` — Solid fill colour (`hc:winBrush/@faceColor`); `None` when the shape is not filled.
- `Shape.flip_horizontal` (읽기·쓰기) → `bool` — Whether the object is flipped left-right (`hp:flip/@horizontal`, Hancom's 좌우 대칭).
- `Shape.flip_vertical` (읽기·쓰기) → `bool` — Whether the object is flipped up-down (`hp:flip/@vertical`, Hancom's 상하 대칭).
- `Shape.height` (읽기) → `int` — The shape's own height as drawn, before it is turned (HWPUNIT); see `width`.
- `Shape.inst_id` (읽기) → `str | None` — The shape's instance id (`instid`, or `id` when it has none).
- `Shape.iter_paragraphs(*, where=...)` → `Iterator[ParagraphPlace]` — Every paragraph inside this shape, in document order, with where it sits: its text box's (`"text_box"`), its caption's (`"caption"`), those of a group's members and of ta…
- `Shape.line_color` (읽기·쓰기) → `str | None` — The line colour (`hp:lineShape/@color`); `None` without one. Setting it changes a line the shape has.
- `Shape.line_style` (읽기·쓰기) → `str | None` — The `style` of the shape's `hp:lineShape`, or `None` when it has none.
- `Shape.line_width_mm` (읽기·쓰기) → `float | None` — The width the shape's line is drawn with, in mm (`hp:lineShape/@width`, read to a hundredth: 33 HWPUNIT is 0.12); `None` without a line.
- `Shape.locked` (읽기) → `bool` — Whether the object is locked (`lock`, Hancom's 개체 보호하기): it cannot be selected, moved or resized in Hancom. Read only.
- `Shape.members` (읽기) → `tuple[Shape | InlineObject, ...]` — A group's (`hp:container`) members in order -- drawing shapes, pictures and groups in it, each a model object (a text box's text: `member.draw_text`);
- `Shape.move_to(paragraph, *, offset=..., keep_order=...)` — Move this object into *paragraph* at character *offset* (`None`: the end), as cutting and pasting it in Hancom does.
- `Shape.numbering_type` (읽기·쓰기) → `str` — Which caption numbering the object counts in (`numberingType`): `"PICTURE"`, `"TABLE"`, `"EQUATION"` or `"NONE"` (the schema default, also when not given).
- `Shape.offset` (읽기) → `int | None` — Where it stands in its paragraph's text: the number of characters before it, counted as `paragraph.text` counts (`None` when it is in no run of a paragraph).
- `Shape.out_margins` (읽기) → `CellMargins` — The room kept between the object and the text around it (`hp:outMargin`), in HWPUNIT, as `hwpx.objects.CellMargins` (`table.out_margins`'s type); zeros when it has none.
- `Shape.position` (읽기) → `ObjectPosition` — Where the object sits (`hwpx.objects.ObjectPosition`): as a character or floating, how text goes around it, its frames, alignment and offsets.
- `Shape.remove(*, remove_orphaned=...)` — Take this object out of its paragraph, as Hancom deletes it, the way `table.remove()` does.
- `Shape.remove_draw_text()` → `bool` — Remove this shape's `hp:drawText` if present. Returns whether one was removed.
- `Shape.resize(width=..., height=...)` — Draw the shape *width* x *height* (HWPUNIT); give one alone to keep the aspect ratio.
- `Shape.rotation` (읽기·쓰기) → `int` — The angle the object is turned by, in degrees clockwise (`hp:rotationInfo/@angle`); 0 when it has none.
- `Shape.section` (읽기) → `Section | None` — The section (`hwpx.model.Section`) whose part holds *obj* -- a picture, equation, shape or table, also one in a table cell, a text box, a header or footer, a footnote or…
- `Shape.set_attribute(name, value)` — Update or remove attribute *name* (read one: `shape.attributes.get(name)`).
- `Shape.set_draw_text(text, *, name=..., editable=..., margin=..., char_pr_id_ref=..., para_pr_id_ref=..., vertical_alignment=...)` → `DrawText` — Create (or replace the text of) this shape's `hp:drawText`.
- `Shape.set_out_margins(*, left=..., right=..., top=..., bottom=...)` → `CellMargins` — Set the object's outer margins (`hp:outMargin`) and return them, as `table.set_out_margins` sets a table's.
- `Shape.set_position(*, treat_as_char=..., text_wrap=..., horizontal_offset=..., vertical_offset=..., horizontal_relative_to=..., vertical_relative_to=..., horizontal_alignment=..., vertical_alignment=..., flow_with_text=..., allow_overlap=...)` — Place an object (equation, picture, OLE, text art...): as a character in the line or floating, how the text goes around it, and where it floats.
- `Shape.shape_type` (읽기) → `str` — Return the local tag name (e.g. `'line'`, `'rect'`, `'ellipse'`).
- `Shape.ungroup()` → `tuple[Shape | InlineObject, ...]` — Take this group (`hp:container`) apart as Hancom does and return its members, now objects of their own in this paragraph, in the order they stand there (the last member f…
- `Shape.width` (읽기) → `int` — The shape's own width as drawn, before it is turned (HWPUNIT) -- the size `resize` takes, see `shape_position.own_size`; unturned, the width of `hp:sz` (`box_width`).
- `Shape.z_order` (읽기·쓰기) → `int` — The object's `zOrder`: objects with a higher one are drawn over those with a lower one.

### `hwpx.model.Table`

A table (`<hp:tbl>`). Set it through the names below, not through `.element`.

- `Table.add_cell_zone(cell_range, *, border_fill_id_ref)` → `CellZone` — Draw the border fill *border_fill_id_ref* over the cells of *cell_range* (`"A2:B3"`) as one area, a cell zone (`hp:cellzone`), and return it as `cell_zones` reads it.
- `Table.alignment` (읽기·쓰기) → `Alignment` — Where the table sits across its line: `hwpx.objects.Alignment` `LEFT`, `CENTER` or `RIGHT` (also a `str`: `table.alignment == "CENTER"` holds).
- `Table.border_fill` (읽기) → `BorderFillInfo | None` — The table's own four lines, diagonal and solid fill (`border_fill_id_ref`) as a value, `TableCell.border_fill`'s type; `None` when the id names none.
- `Table.border_fill_id_ref` (읽기·쓰기) → `str | None` — The id of the table's own `hh:borderFill` (`hp:tbl/@borderFillIDRef`): the border and fill of the table itself.
- `Table.cell(row, col)` → `TableCell` — The cell covering grid position (*row*, *col*), from 0 (a merged cell's anchor).
- `Table.cell_map` (읽기) → `tuple[tuple[GridPosition, ...], ...]` — The table's grid: `cell_map[row][col]` is the grid position at that row and column, naming the cell that covers it (a merged cell covers several).
- `Table.cell_spacing` (읽기·쓰기) → `int` — The room between the table's cells and around them (`hp:tbl/@cellSpacing`, HWPUNIT); 0 when they touch.
- `Table.cell_zones` (읽기) → `tuple[CellZone, ...]` — The table's cell zones (`hp:cellzoneList/hp:cellzone`): rectangles of cells drawn with a border fill of their own over the cells' own, in document order.
- `Table.cells_in(cell_range=...)` → `tuple[TableCell, ...]` — The cells in *cell_range* (`"A1:C2"`, `"B2"`; `None`: the whole table), each once, in reading order. A merged cell counts when any part of it is in the range.
- `Table.column_count` (읽기) → `int` — Number of columns: the table's `colCnt`, or the number of cells in the first row when it does not say.
- `Table.column_widths` (읽기) → `tuple[int, ...]` — Each grid column's width in HWPUNIT, left to right, read from the cells' `hp:cellSz` as Hancom lays the grid out (a merged cell wider than its columns widens the last of…
- `Table.columns` (읽기) → `tuple[TableColumn, ...]` — The table's grid columns, left to right (`len(table.columns) == table.column_count`).
- `Table.copy_after(paragraph=...)` → `Table` — Put a copy of the table in a new paragraph right after *paragraph* and return the copy.
- `Table.copy_rows(rows, *, to, source=...)` → `tuple[TableRow, ...]` — Put a copy of the rows *rows* of *source* (`None`: this table; another table of the same document, of the same columns) in front of row *to* of this table.
- `Table.copy_to(paragraph, *, offset=...)` → `Table` — Put a copy of this table into *paragraph* at *offset* (`None`: the end) and return it, as `copy_after` copies (fresh ids, fields renumbered, no line layout caches);
- `Table.delete_columns(cols)` — Delete the grid columns *cols* (one index or several), sharing their width out among the columns left so that the table keeps its width.
- `Table.delete_rows(rows)` — Delete the physical rows *rows* (one index or several).
- `Table.equalize_column_widths()` — 행마다 칸 너비를 같게 한다(한/글 "셀 너비를 같게"와 같은 결과).
- `Table.equalize_row_heights()` — 모든 행 높이를 같게 만든다(6.13 트레인㊻, 갭"셀 높이를 같게").
- `Table.header_rows` (읽기) → `int` — How many rows from the top hold only title cells (`HwpxOxmlTableCell.is_header`).
- `Table.height` (읽기) → `int` — Declared table height in HWP units.
- `Table.in_margins` (읽기) → `CellMargins` — The table's default inner cell margins (`hp:inMargin`), in HWPUNIT; zeros when it has none.
- `Table.insert_columns(ref_col, count=..., *, side=..., copy_content=...)` — Insert *count* empty columns right (*side* `"left"`: left) of grid column *ref_col*, as Hancom inserts columns.
- `Table.insert_rows(ref_row, count=..., *, side=..., copy_content=...)` — Insert *count* empty rows below (*side* `"above"`: above) physical row *ref_row*, as Hancom inserts rows.
- `Table.iter_grid()` → `Iterator[GridPosition]` — Yield grid-aware mappings for every logical table position.
- `Table.locked` (읽기) → `bool` — Whether the object is locked (`lock`, Hancom's 개체 보호하기): it cannot be selected, moved or resized in Hancom. Read only.
- `Table.merge_cells(start_row, start_col=..., end_row=..., end_col=...)` → `TableCell` — Merge a rectangle of cells into its top-left cell and return that cell.
- `Table.move_rows(rows, *, to, source=...)` → `tuple[TableRow, ...]` — Move the physical rows *rows* (one row number or a run of them, as `delete_rows` takes) in front of row *to* -- counted before the move;
- `Table.move_to(paragraph, *, offset=...)` — Move this table into *paragraph* at character *offset* (`None`: the end), with the same rules as a picture's or shape's `move_to`: *paragraph* is a paragraph of the same…
- `Table.no_adjust` (읽기·쓰기) → `bool` — `hp:tbl/@noAdjust` as written (Hancom's 표 속성 "자동으로 크기 조절" turned off). Setting it takes `True` or `False` (`table-no-adjust-value`).
- `Table.numbering_type` (읽기·쓰기) → `str` — Which caption numbering the object counts in (`numberingType`): `"PICTURE"`, `"TABLE"`, `"EQUATION"` or `"NONE"` (the schema default, also when not given).
- `Table.offset` (읽기) → `int | None` — Where it stands in its paragraph's text: the number of characters before it, counted as `paragraph.text` counts (`None` when it is in no run of a paragraph).
- `Table.out_margins` (읽기) → `CellMargins` — The table's outer margins (`hp:outMargin`: the room kept around it), in HWPUNIT; zeros when it has none.
- `Table.page_split` (읽기·쓰기) → `str` — How the table splits where a page ends (`hp:tbl/@pageBreak`, Hancom's 표 속성 → 쪽 경계에서). (Not `Paragraph.page_break`, the page break before a paragraph.)
- `Table.position` (읽기) → `ObjectPosition` — Where the object sits (`hwpx.objects.ObjectPosition`): as a character or floating, how text goes around it, its frames, alignment and offsets.
- `Table.remove(*, remove_orphaned=...)` — Take this table out of its paragraph, as Hancom deletes a table.
- `Table.remove_cell_zone(index)` — Take cell zone *index* (of `cell_zones`) away; its cells show their own borders and fills again. The list goes with its last zone, as Hancom writes a table without zones.
- `Table.repeat_header` (읽기·쓰기) → `bool` — Whether the title rows repeat at the top of each page the table runs onto (`hp:tbl/@repeatHeader`, Hancom's 표 속성 → 제목 줄 자동 반복).
- `Table.row_count` (읽기) → `int` — Number of rows: the table's `rowCnt`, or the number of `hp:tr` when it does not say.
- `Table.row_heights` (읽기) → `tuple[int, ...]` — Each row's stored height in HWPUNIT, top to bottom, read from the cells' `hp:cellSz` (Hancom draws a row taller when its text needs it).
- `Table.rows` (읽기) → `tuple[TableRow, ...]` — The table's rows (its `hp:tr`), top to bottom.
- `Table.section` (읽기) → `Section | None` — The section (`hwpx.model.Section`) whose part holds *obj* -- a picture, equation, shape or table, also one in a table cell, a text box, a header or footer, a footnote or…
- `Table.set_borders(cell_range=..., *, sides=..., line_type=..., border_width_mm=..., color=..., inner=...)` — Draw one kind of line on the cells of *cell_range* (`None`: the whole table).
- `Table.set_cell_border_fill(row, col, border_fill_id_ref)` — Point one cell at a header `borderFill` definition.
- `Table.set_cell_borders(row, col, *, color, line_type=...)` — Change four existing border colors/types, preserving fill and widths.
- `Table.set_cell_fill_gradient(row, col, colors, *, gradient_type=..., angle=...)` — Fill one cell's background with an `hc:gradation` (Core XML schema.xml:710-803). *colors* needs at least two `#RRGGBB` values;
- `Table.set_cell_fill_image(row, col, image, *, mode=...)` — Fill one cell's background with a `doc.media.add_image(...)` item.
- `Table.set_cell_shading(row, col, color)` — Fill one cell with *color*; its lines stay (a fill derived from its own, as `set_shading`).
- `Table.set_cell_text(row, col, text, *, logical=..., split_merged=..., preserve_format=..., split_paragraphs=..., fit=..., ledger=...)` → `FitResult | None` — Set cell text. When *fit* is given, run the FormFit engine (plan §2 C).
- `Table.set_cell_zone(index, *, cell_range=..., border_fill_id_ref=...)` → `CellZone` — Move cell zone *index* (of `cell_zones`) to *cell_range* and/or give it the border fill *border_fill_id_ref*, checked as `add_cell_zone` checks them, and return it as it…
- `Table.set_column_width(col, width)` — Give grid column *col* the width *width* (HWPUNIT): every cell crossing it grows or shrinks by the difference, and so does the table (the other columns keep theirs).
- `Table.set_column_widths(weights)` — Share the table's width out among its columns by *weights* -- relative weights, **not** widths in HWPUNIT: the table keeps its width.
- `Table.set_header_rows(count, *, repeat=...)` — Make the first *count* rows the table's title rows, and repeat them on each page (*repeat*).
- `Table.set_in_margins(*, left=..., right=..., top=..., bottom=...)` → `CellMargins` — Set the table's default inner cell margins (`hp:inMargin`) and return them, as `set_out_margins` sets the outer ones.
- `Table.set_out_margins(*, left=..., right=..., top=..., bottom=...)` → `CellMargins` — Set the table's outer margins (`hp:outMargin`, the room between the table and the text around it) and return them, as `HwpxOxmlTableCell.set_margins` sets a cell's.
- `Table.set_position(*, treat_as_char=..., text_wrap=..., horizontal_offset=..., vertical_offset=..., horizontal_relative_to=..., vertical_relative_to=..., horizontal_alignment=..., vertical_alignment=..., flow_with_text=..., allow_overlap=...)` — Place an object (equation, picture, OLE, text art...): as a character in the line or floating, how the text goes around it, and where it floats.
- `Table.set_row_height(row, height)` — Give row *row* the stored height *height* (HWPUNIT): every cell crossing it grows or shrinks by the difference, and so does the table.
- `Table.set_row_heights(heights)` — 행마다 높이(HWPUNIT)를 주고 표 높이를 그 합으로 맞춘다.
- `Table.set_shading(cell_range=..., *, color)` — Fill the cells of *cell_range* (`None`: the whole table) with *color* (`#RRGGBB`), or take their fill away (`None`).
- `Table.set_width(width, *, proportional=...)` — Make the table *width* wide (HWPUNIT). With *proportional* every column keeps its share of the width (none narrower than Hancom draws it);
- `Table.split_cell(row, col, *, rows=..., cols=...)` — Split the cell at (*row*, *col*) into *rows* x *cols* cells (2..63 each), as Hancom does.
- `Table.split_merged_cell(row, col)` → `TableCell` — Split the merged cell covering (*row*, *col*) back into single cells; return the one at (*row*, *col*). A cell that is not merged is returned as it is.
- `Table.text_wrap` (읽기) → `str | None` — How the body text goes around the table (`hp:tbl/@textWrap`, e.g. `"TOP_AND_BOTTOM"`), as written; set it with `set_position`.
- `Table.width` (읽기) → `int` — The table's width in HWPUNIT (`hp:sz/@width`).
- `Table.z_order` (읽기·쓰기) → `int` — The object's `zOrder`: objects with a higher one are drawn over those with a lower one.

### `hwpx.model.TableCell`

A table cell (`<hp:tc>`). Set it through the names below, not through `.element`.

- `TableCell.add_paragraph(text=..., *, para_pr_id_ref=..., style=..., char_pr_id_ref=...)` → `Paragraph` — Append a paragraph to this cell and return it.
- `TableCell.add_table(rows, cols, *, width=..., height=..., border_fill_id_ref=..., treat_as_char=..., page_split=..., header_rows=...)` → `Table` — Insert a nested table inside this cell.
- `TableCell.address` (읽기) → `tuple[int, int]` — `(row, column)` of the cell as the file stores it (`hp:cellAddr`); `(0, 0)` when the cell has none.
- `TableCell.address_written` (읽기) → `bool` — Whether the cell's `hp:cellAddr` is written with both of its numbers (Hancom writes it in every cell).
- `TableCell.border_fill` (읽기) → `BorderFillInfo | None` — The cell's four lines, diagonal and solid fill as a value (`doc.styles.border_fill`'s type): the `hh:borderFill` the cell names, else the table's.
- `TableCell.border_fill_id_ref` (읽기·쓰기) → `str | None` — The id of the `hh:borderFill` the cell names (`hp:tc/@borderFillIDRef`), as written: its four lines, diagonals and fill.
- `TableCell.clear()` — Empty the cell: its paragraphs, tables and objects go, one empty paragraph stays.
- `TableCell.editable` (읽기·쓰기) → `bool` — Whether the cell can be typed into while the document is in form mode (`hp:tc/@editable`, Hancom's 양식 모드에서 편집 가능).
- `TableCell.has_sub_list` (읽기) → `bool` — Whether the cell holds its paragraphs in an `hp:subList`, as Hancom writes every cell.
- `TableCell.height` (읽기) → `int` — Height of the cell in HWPUNIT (`hp:cellSz`); 0 when the cell has none. Set it with `set_size`.
- `TableCell.is_header` (읽기·쓰기) → `bool` — Whether the cell is a title cell (`hp:tc/@header`, Hancom's 셀 속성 → 제목 셀).
- `TableCell.margins` (읽기) → `CellMargins` — The inner margins Hancom lays this cell out with, in HWPUNIT.
- `TableCell.paragraphs` (읽기) → `tuple[Paragraph, ...]` — The paragraphs inside this cell's `<hp:subList>`, in order -- or, in a cell some writer gave its paragraphs as its own children (no `hp:subList`, `has_sub_list` `False`),…
- `TableCell.protected` (읽기·쓰기) → `bool` — Whether the cell is protected (`hp:tc/@protect`, Hancom's 셀 보호): its content cannot be changed in Hancom. Setting it takes `True` or `False` (`table-cell-flag-value`).
- `TableCell.remove()` — Refused: taking one cell out of the grid leaves a hole Hancom cannot lay out.
- `TableCell.set_margins(*, left=..., right=..., top=..., bottom=...)` → `CellMargins` — Give this cell its own inner margins and return them.
- `TableCell.set_size(width=..., height=...)` — Set the cell's width and/or height in HWPUNIT (`hp:cellSz`); an argument left `None` is not changed.
- `TableCell.set_span(row_span, col_span)` — Write the cell's `hp:cellSpan` (values below 1 become 1). This writes the span alone: to merge cells use `table.merge_cells(...)`, which also takes care of the cells that…
- `TableCell.set_text(value, *, preserve_format=..., split_paragraphs=...)` — Replace the cell's text. The same text changes nothing. A line break (`"\n"`, `"\r\n"` or `"\r"`) is written as an `hp:lineBreak`;
- `TableCell.span` (읽기) → `tuple[int, int]` — `(row_span, col_span)` of the cell (`hp:cellSpan`); `(1, 1)` when the cell has none.
- `TableCell.tables` (읽기) → `tuple[Table, ...]` — The tables nested inside this cell, in order.
- `TableCell.text` (읽기·쓰기) → `str` — The text of the cell: its paragraphs joined with `" "`. Assigning replaces it (the same as `set_text(value)`).
- `TableCell.text_direction` (읽기·쓰기) → `str` — How the cell's text runs (`hp:subList/@textDirection`): `"HORIZONTAL"`, left to right in lines going down, or `"VERTICAL"`, top to bottom (Hancom's 셀 속성 → 세로쓰기).
- `TableCell.vertical_alignment` (읽기·쓰기) → `str` — Where the cell's lines sit between its top and bottom: `"TOP"`, `"CENTER"` or `"BOTTOM"` (`hp:subList/@vertAlign`;
- `TableCell.width` (읽기) → `int` — Width of the cell in HWPUNIT (`hp:cellSz`); 0 when the cell has none. Set it with `set_size`.

### `hwpx.model.TableColumn`

A column of a table's grid. Hancom stores no column element: a column is the cells starting at it and its width is read from their `hp:cellSz`.

- `TableColumn.cells` (읽기) → `tuple[TableCell, ...]` — The cells starting in this column (`colAddr` equal to it), top to bottom.
- `TableColumn.index` (읽기) → `int` — The column's place in the table's grid, from 0.
- `TableColumn.width` (읽기·쓰기) → `int` — The column's width on the table's grid, in HWPUNIT (`HwpxOxmlTable.column_widths`). Setting it is `HwpxOxmlTable.set_column_width`.

### `hwpx.model.TableRow`

Represents a table row.

- `TableRow.cells` (읽기) → `tuple[TableCell, ...]` — The row's cells (its `hp:tc`), left to right.
- `TableRow.height` (읽기·쓰기) → `int` — The row's stored height in HWPUNIT (`HwpxOxmlTable.row_heights`); Hancom draws it taller when its text needs more room. Setting it is `HwpxOxmlTable.set_row_height`.
- `TableRow.index` (읽기) → `int` — The row's place in the table, from 0 (its `hp:tr` among the table's).

### `hwpx.model.Version`

Represents the `version.xml` part.

(index-objects)=
## 값 객체 `hwpx.objects`

메서드가 돌려주거나 받는 값이다.

### `hwpx.objects.Alignment`

A paragraph's horizontal alignment (`hh:align/@horizontal`), read by `paragraph.alignment`. A `str` too: `p.alignment == "CENTER"` holds.

값: `LEFT`, `CENTER`, `RIGHT`, `JUSTIFY`, `DISTRIBUTE`, `DISTRIBUTE_SPACE`

### `hwpx.objects.AutoNumber`

An automatic number in the text (`hp:autoNum`): a page, footnote, picture, table or equation number Hancom counts itself.

필드: `kind`, `number`, `format_type`, `prefix`, `suffix`, `superscript`, `paragraph`

- `AutoNumber.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.BeginNumbers`

Where the document's counts start (`hh:beginNum` in header.xml).

필드: `page`, `footnote`, `endnote`, `picture`, `table`, `equation`

- `BeginNumbers.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.BinaryItem`

Metadata for one embedded binary asset (image, OLE object, …) in `BinData/`.

필드: `item_id`, `format`, `href`, `size`

### `hwpx.objects.Bookmark`

A bookmark and where it starts.

필드: `name`, `kind`, `text`, `location`, `element`

- `Bookmark.offset` (읽기) → `int | None` — Where it stands in its paragraph's text: the number of characters before it, counted as `paragraph.text` counts (`None` when it is in no run of a paragraph).
- `Bookmark.remove()` — Remove the bookmark. A bookmark spanning text (`kind="field"`) loses its two marks and its text stays. The paragraph is laid out again.
- `Bookmark.rename(name)` → `Bookmark` — Give the bookmark the name *name* and return it so named.
- `Bookmark.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.BorderFillInfo`

A typed read of one `hh:borderFill` (`doc.styles.border_fill`).

필드: `id`, `left`, `right`, `top`, `bottom`, `diagonal`, `fill`, `fill_kinds`

- `BorderFillInfo.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.BorderLine`

One side of an `hh:borderFill` (`doc.styles.border_fill`).

필드: `type`, `width_mm`, `color`

- `BorderLine.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.Bullet`

Bullet(id: 'Optional[int]', raw_id: 'Optional[str]', char: 'str', checked_char: 'Optional[str]', use_image: 'bool', para_head: 'BulletParaHead', image: 'Optional[GenericE…

필드: `id`, `raw_id`, `char`, `checked_char`, `use_image`, `para_head`, `image`, `attributes`, `other_children`

- `Bullet.matches_id(bullet_id_ref)` → `bool` — Whether the id given names this definition. Ids are compared as text, and as numbers when both are numbers, so `"3"` and `3` both match.

### `hwpx.objects.Button`

A live view over one `<hp:btn>` (명령 단추) element.

- `Button.caption` (읽기) → `str` — The control's caption text (`""` when it has none).
- `Button.element` (읽기) → `Element` — The wrapped form object element — the escape hatch.
- `Button.index` (읽기) → `int` — This object's position among the document's objects of its kind.
- `Button.name` (읽기) → `str` — The control's `name` attribute (`""` when it has none).
- `Button.paragraph` (읽기) → `Paragraph | None` — The paragraph hosting this object, when it could be located.
- `Button.section` (읽기) → `Section` — The section this object lives in (its number: `doc.sections.index(obj.section)`).

### `hwpx.objects.Caption`

Live view of an object's `hp:caption` — table/figure caption text.

- `Caption.add_paragraph(text=..., *, style=..., para_pr_id_ref=..., char_pr_id_ref=...)` → `Paragraph` — Append a paragraph holding *text* to the caption and return it. *style* (a name, an id or a `Style`) also gives it that style's paragraph and character shapes unless they…
- `Caption.full_size` (읽기) → `bool` — Whether the caption spans the object and its margins (`fullSz`).
- `Caption.gap` (읽기) → `int` — Gap between the caption and its object in HWPUNIT.
- `Caption.number` (읽기) → `int | None` — The caption's first automatic number, as Hancom counts it, or `None`.
- `Caption.paragraphs` (읽기) → `tuple[Paragraph, ...]` — The caption's paragraphs.
- `Caption.side` (읽기) → `str` — Where the caption sits relative to its object: `"LEFT"`, `"RIGHT"`, `"TOP"` or `"BOTTOM"` (`"LEFT"` when the file does not say).
- `Caption.text` (읽기) → `str` — The caption's paragraphs joined with newlines, omitting automatic numbers.
- `Caption.width` (읽기) → `int | None` — The caption's width in HWPUNIT, or `None` when the file does not say.

### `hwpx.objects.CellField`

A live view over one named table cell -- Hancom's cell field (`hp:tc@name`).

- `CellField.cell` (읽기) → `Any` — The table cell that carries the field name.
- `CellField.name` (읽기) → `str` — The cell's field name (`hp:tc/@name`).
- `CellField.text` (읽기·쓰기) → `str` — The text of the cell.
- `CellField.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.CellMargins`

A table cell's inner margins in HWPUNIT, as `cell.margins` reads them.

필드: `left`, `right`, `top`, `bottom`

- `CellMargins.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.CellZone`

One cell zone of a table (`hp:cellzone`, `table.cell_zones`): the rectangle of cells from (`row`, `col`) to (`end_row`, `end_col`), both included, drawn with the border f…

필드: `row`, `col`, `end_row`, `end_col`, `border_fill_id_ref`

- `CellZone.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.CheckBox`

A live view over one `<hp:checkBtn>` element.

- `CheckBox.caption` (읽기) → `str` — The control's caption text (`""` when it has none).
- `CheckBox.checked` (읽기·쓰기) → `bool` — Whether the box is checked (its `value` is `CHECKED`).
- `CheckBox.element` (읽기) → `Element` — The wrapped `<hp:checkBtn>` element — the escape hatch.
- `CheckBox.index` (읽기) → `int` — This check box's position among every check box in the document.
- `CheckBox.name` (읽기) → `str` — The control's `name` attribute (`""` when it has none).
- `CheckBox.offset` (읽기) → `int | None` — Where it stands in its paragraph's text: the number of characters before it, counted as `paragraph.text` counts (`None` when it is in no run of a paragraph).
- `CheckBox.paragraph` (읽기) → `Paragraph | None` — The paragraph hosting this check box, when it could be located.
- `CheckBox.section` (읽기) → `Section` — The section this check box lives in (its number: `doc.sections.index(cb.section)`).
- `CheckBox.value` (읽기) → `str` — The raw OWPML value token (`"CHECKED"` / `"UNCHECKED"`).

### `hwpx.objects.ClearBodyReport`

The outcome of blanking a section down to a template (`Section.clear_body`).

필드: `removed_paragraphs`, `removed_runs`, `stripped_run_children`, `control_content`, `stripped_controls`, `stripped_section_stories`, `kept_column_paragraphs`

- `ClearBodyReport.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.ColumnDefinition`

One column layout (`hp:colPr`), as `doc.page.columns()` reads it.

필드: `count`, `type`, `layout`, `same_size`, `gap`, `widths`, `separator`, `paragraph`

- `ColumnDefinition.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.ColumnLayout`

Column count/gap applied by `doc.page.setup(columns=...)`.

필드: `count`, `gap_mm`

- `ColumnLayout.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.ComboBox`

A live view over one `<hp:comboBox>` (콤보 상자) element.

- `ComboBox.editable_text` (읽기) → `bool` — Whether the user may type a value that is not in the list (`editEnable`).
- `ComboBox.element` (읽기) → `Element` — The wrapped form object element — the escape hatch.
- `ComboBox.index` (읽기) → `int` — This object's position among the document's objects of its kind.
- `ComboBox.items` (읽기) → `tuple[tuple[str, str], ...]` — The list items as `(display_text, value)` pairs, in order.
- `ComboBox.name` (읽기) → `str` — The control's `name` attribute (`""` when it has none).
- `ComboBox.paragraph` (읽기) → `Paragraph | None` — The paragraph hosting this object, when it could be located.
- `ComboBox.section` (읽기) → `Section` — The section this object lives in (its number: `doc.sections.index(obj.section)`).
- `ComboBox.text` (읽기·쓰기) → `str` — The text the box shows. Hancom keeps no list of choices in the file (its .hwp form object has none): it writes the box's text as the value of the box's one list item (`hp…
- `ComboBox.value` (읽기·쓰기) → `str` — The selected value (`selectedValue`; `""` when none is selected).

### `hwpx.objects.ComposedCharacter`

A live view over one 글자 겹치기 (`hp:compose`): characters set over each other, in a frame or without one (원문자 ①, 합자).

- `ComposedCharacter.arrangement` (읽기·쓰기) → `str` — `"SPREAD"` (the characters spread inside the frame) or `"OVERLAP"` (drawn over each other), `composeType`; `"SPREAD"` when the file does not say.
- `ComposedCharacter.char_pr_id_refs` (읽기) → `tuple[str, ...]` — The character shapes its places name (`hp:charPr/@prIDRef`), in order; the places Hancom leaves pointing nowhere (`4294967295`) are left out.
- `ComposedCharacter.element` (읽기) → `Any` — The wrapped element — the escape hatch.
- `ComposedCharacter.frame` (읽기·쓰기) → `str` — The frame drawn around the characters (`circleType`); `"SHAPE_CIRCLE"`, the schema default, when the file does not say. `"CHAR"` draws none.
- `ComposedCharacter.inner_size` (읽기) → `int` — The size step of the characters inside the frame, as Hancom wrote it (`charSz`).
- `ComposedCharacter.paragraph` (읽기) → `Paragraph` — The paragraph holding it now (a table cell's, a text box's, a note's or a header's own paragraph when it sits there).
- `ComposedCharacter.remove(*, keep_text=...)` — Take it away. Its characters stay where it was as plain text in the run's character shape; `keep_text=False` takes them away too. The paragraph is laid out again.
- `ComposedCharacter.text` (읽기·쓰기) → `str` — The characters set over each other (`composeText`).
- `ComposedCharacter.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.ContainerMember`

One shape inside a group (`<hp:container>`), placed at (*x*, *y*) in the group's own top-left-anchored local coordinate space (HWPUNIT — the same convention `_create_poly…

필드: `element`, `x`, `y`, `text`, `members`

- `ContainerMember.ellipse(x, y, width, height, *, line_color=..., line_width_mm=..., fill_color=...)` → `ContainerMember` — An ellipse member — see `_create_ellipse_element`.
- `ContainerMember.group(x, y, members)` → `ContainerMember` — A group inside the group, placed at (*x*, *y*) and holding *members* in its own local space, as Hancom keeps a group that was grouped again.
- `ContainerMember.line(start_x, start_y, end_x, end_y, *, line_color=..., line_width_mm=...)` → `ContainerMember` — A line member from (*start_x*, *start_y*) to (*end_x*, *end_y*) in the group's space.
- `ContainerMember.picture(x, y, width, height, image)` → `ContainerMember` — A picture member showing *image*: the binary item `doc.media.add_image <hwpx._document.ns.media.MediaNamespace.add_image>` returned, or its id.
- `ContainerMember.polygon(x, y, points, *, line_color=..., line_width_mm=..., fill_color=..., closed=...)` → `ContainerMember` — A polygon member — see `_create_polygon_element`. It is closed (the first vertex repeated at the end) unless *closed* is false.
- `ContainerMember.rect(x, y, width, height, *, ratio=..., line_color=..., line_width_mm=..., fill_color=...)` → `ContainerMember` — A rectangle member — see `_create_rectangle_element`.
- `ContainerMember.text_box(x, y, width, height, text, *, ratio=..., line_color=..., line_width_mm=..., fill_color=..., name=..., editable=..., margin=..., char_pr_id_ref=..., para_pr_id_ref=..., vertical_alignment=...)` → `ContainerMember` — A rectangle holding *text*, as `HwpxOxmlShape.set_draw_text` writes it (same *name*, *editable*, *margin*, *char_pr_id_ref*, *para_pr_id_ref* and *vertical_alignment*).

### `hwpx.objects.CrossReference`

A live view over one cross reference (`<hp:fieldBegin type="CROSSREF">`, 상호 참조).

- `CrossReference.content_type` (읽기·쓰기) → `str` — What the reference shows (the field's `RefContentType` parameter, such as `OBJECT_TYPE_PAGE` or `OBJECT_TYPE_NUMBER`).
- `CrossReference.element` (읽기) → `Any` — The field's begin element (`hp:fieldBegin`).
- `CrossReference.hyperlink` (읽기·쓰기) → `bool` — Whether the reference is also a link to its target (`RefHyperLink`).
- `CrossReference.location` (읽기) → `FieldLocation` — Where the cross reference was when it was read.
- `CrossReference.offset` (읽기) → `int | None` — Where it stands in its paragraph's text: the number of characters before it, counted as `paragraph.text` counts (`None` when it is in no run of a paragraph).
- `CrossReference.parameters` (읽기) → `tuple[FieldParameter, ...]` — The field's parameters as `FieldParameter` values, in file order.
- `CrossReference.ref_type` (읽기) → `str` — The kind of target (the field's `RefType` parameter).
- `CrossReference.remove(*, keep_text=...)` — Take the cross reference out (its begin and end): the text it shows stays as plain text, or goes too with `keep_text=False`. The paragraph is laid out again.
- `CrossReference.set_target(target)` — Point the cross reference at *target*: an outline paragraph (개요, `TARGET_OUTLINE`), a bookmark (a `Bookmark` or its name, `TARGET_BOOKMARK`) or a table (`TARGET_TABLE`) o…
- `CrossReference.target` (읽기) → `str` — What the reference points at: the field's `RefPath` without its leading `?` and trailing `;`.
- `CrossReference.text` (읽기) → `str` — The text the reference shows in the document now.
- `CrossReference.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.DocumentMetadata`

`opf:metadata` -- `content.hpf` 파트의 문서 속성 블록.

필드: `title`, `language`, `creator`, `subject`, `description`, `keyword`, `lastsaveby`, `created_date`, `modified_date`, `date`

### `hwpx.objects.DocumentOptions`

Document-wide options and compatibility settings in header.xml.

필드: `target_program`, `layout_compatibility`, `link_path`, `page_inherit`, `footnote_inherit`, `license_type`, `license_flag`, `license_lang`

- `DocumentOptions.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.EditBox`

A live view over one `<hp:edit>` (입력 상자) element.

- `EditBox.element` (읽기) → `Element` — The wrapped form object element — the escape hatch.
- `EditBox.index` (읽기) → `int` — This object's position among the document's objects of its kind.
- `EditBox.multi_line` (읽기) → `bool` — Whether the box takes more than one line (`multiLine`).
- `EditBox.name` (읽기) → `str` — The control's `name` attribute (`""` when it has none).
- `EditBox.paragraph` (읽기) → `Paragraph | None` — The paragraph hosting this object, when it could be located.
- `EditBox.read_only` (읽기) → `bool` — Whether the box is read-only (`readOnly`).
- `EditBox.section` (읽기) → `Section` — The section this object lives in (its number: `doc.sections.index(obj.section)`).
- `EditBox.text` (읽기·쓰기) → `str` — The text in the box (`""` when it has none).

### `hwpx.objects.FieldControl`

A field's start (`<hp:fieldBegin>`) read as written, whatever its kind (`run.content`).

필드: `field_type`, `field_id`, `name`, `parameters`, `element`

- `FieldControl.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.FieldFillResult`

The outcome of filling one form field (`doc.fields.fill`).

필드: `field`, `before`, `after`, `style_preserved`, `style_before`, `style_after`, `fit`

- `FieldFillResult.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.FieldLocation`

Where a `FormField` sits in the document — 5 index keys, one type.

필드: `section_index`, `paragraph_index`, `paragraph_index_in_section`, `run_index`, `child_index`

- `FieldLocation.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.FieldParameter`

One `<hp:...Param>` entry carried on a field's `<hp:fieldBegin>`.

필드: `name`, `value`

- `FieldParameter.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.Font`

Font(id: 'Optional[int]', face: 'str', type: 'Optional[str]', is_embedded: 'bool', item_id: 'Optional[str]', substitution: 'Optional[FontSubstitution]' = None, type_info:…

필드: `id`, `face`, `type`, `is_embedded`, `item_id`, `substitution`, `type_info`, `other_children`

### `hwpx.objects.FontReplaceReport`

The outcome of `doc.styles.replace_font`.

필드: `src_face`, `dst_face`, `langs`, `repointed`, `declared`

- `FontReplaceReport.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.FormField`

A live view over one 누름틀(click-here) `<hp:fieldBegin>` control.

- `FormField.editable` (읽기·쓰기) → `bool` — Whether the field may be filled in a form-protected document (양식 모드에서 편집 가능, `hp:fieldBegin/@editable`).
- `FormField.element` (읽기) → `Element` — The wrapped `<hp:fieldBegin>` element — the escape hatch.
- `FormField.end` (읽기) → `int | None` — Where the field ends: the characters before its `fieldEnd` in the paragraph holding it -- the begin's unless the field runs over paragraphs (`end_location` says which).
- `FormField.end_location` (읽기) → `FieldLocation | None` — Where the field's `<hp:fieldEnd>` sits, located as `location` locates the begin; `None` when the field has no end (`has_end` is `False`).
- `FormField.field_id` (읽기) → `str` — The field's id: the `id` of its `hp:fieldBegin`, which its `hp:fieldEnd` names.
- `FormField.field_type` (읽기) → `str` — The field's OWPML type (absorbs the old `control_type` alias).
- `FormField.filled` (읽기) → `bool` — Whether Hancom marks the field as filled in (`hp:fieldBegin/@dirty`): something was typed or filled into it, so it shows its content rather than its 안내문 (`prompt`).
- `FormField.has_end` (읽기) → `bool` — Whether a matching `<hp:fieldEnd>` was found for this field, in its paragraph or in a later paragraph beside it.
- `FormField.is_placeholder` (읽기) → `bool` — Whether the field still shows its prompt text instead of a value.
- `FormField.location` (읽기) → `FieldLocation` — Where the field is (`FieldLocation`: section, paragraph and, in a table, the cell).
- `FormField.memo` (읽기·쓰기) → `str` — The field's memo (도움말, `HelpState`). Assigning it changes the memo; a tab or a line break in it is refused (`field-text-control-unsupported`).
- `FormField.name` (읽기·쓰기) → `str` — The field's name, by which `doc.fields.fill` finds it. Assigning renames it.
- `FormField.offset` (읽기) → `int | None` — Where it stands in its paragraph's text: the number of characters before it, counted as `paragraph.text` counts (`None` when it is in no run of a paragraph).
- `FormField.paragraph` (읽기) → `Paragraph | None` — The paragraph holding the field's begin (a `hwpx.model.Paragraph`): one of the body, a table cell, a text box or a header, where `location` points.
- `FormField.parameters` (읽기) → `tuple[FieldParameter, ...]` — The field's parameters as `FieldParameter` values, in file order.
- `FormField.prompt` (읽기·쓰기) → `str` — 안내문 shown while the field is empty (absorbs the old `instruction` alias).
- `FormField.remove(*, keep_text=...)` — Remove the field (누름틀 지우기).
- `FormField.start` (읽기) → `int | None` — Where the field begins in its paragraph's text (`paragraph.text`'s count) -- `offset`, the characters before its begin; `None` when it is in no run of a paragraph.
- `FormField.text_elements` (읽기) → `tuple[Element, ...]` — The `<hp:t>` elements holding the field's text, what `value` reads, in document order -- the escape hatch, like `element`, for code that locates or edits that text in the…
- `FormField.value` (읽기·쓰기) → `str` — The field's current text content (replaces the old `current_value` key).

### `hwpx.objects.FormulaField`

One table formula Hancom saved (`<hp:fieldBegin type="FORMULA">`), read as written.

필드: `field_id`, `formula`, `result_format`, `last_result`, `command`, `value`, `location`, `cell_address`, `parameters`, `element`

- `FormulaField.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.GenericElement`

Fallback representation for XML elements without a specialised model.

필드: `name`, `tag`, `attributes`, `children`, `text`

### `hwpx.objects.GridPosition`

Mapping between a logical table position and a physical cell.

필드: `row`, `column`, `cell`, `anchor`, `span`

- `GridPosition.col_span` (읽기) → `int` — Number of columns the cell at this position spans.
- `GridPosition.is_anchor` (읽기) → `bool` — Whether this position is the cell's own top-left one; `False` for a position a merged cell covers.
- `GridPosition.row_span` (읽기) → `int` — Number of rows the cell at this position spans.

### `hwpx.objects.Highlight`

One highlighted text range.

필드: `text`, `color`, `paragraph`

- `Highlight.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.Hwp5ConversionReport`

What opening an `.hwp` document could not carry into the document model, as counts by kind (`HwpxDocument.conversion_report`).

필드: `unconverted`, `dropped`, `damaged`

- `Hwp5ConversionReport.has_loss` (읽기) → `bool` — True when any of `unconverted`, `dropped` and `damaged` has a count: the document opened is not the whole `.hwp` file.
- `Hwp5ConversionReport.of(unconverted, dropped, damaged=...)` → `Hwp5ConversionReport` — A report holding read-only copies of *unconverted*, *dropped* and *damaged*.

### `hwpx.objects.Hyperlink`

A live view over one hyperlink (`<hp:fieldBegin type="HYPERLINK">`) and its text.

- `Hyperlink.element` (읽기) → `Any` — The `<hp:fieldBegin>` — the escape hatch.
- `Hyperlink.field_id` (읽기) → `str` — The link field's id (`hp:fieldBegin/@id`).
- `Hyperlink.offset` (읽기) → `int | None` — Where it stands in its paragraph's text: the number of characters before it, counted as `paragraph.text` counts (`None` when it is in no run of a paragraph).
- `Hyperlink.paragraph` (읽기) → `Any` — The paragraph holding the link's start now: after a range holding the link moved to another paragraph (`move_range`), that one -- a change through a link taken before the…
- `Hyperlink.parameters` (읽기) → `tuple[FieldParameter, ...]` — The link's field parameters as written (`Command`, `Path` ...), as `FieldControl` reads every other field's.
- `Hyperlink.remove(*, keep_text=...)` — Take the link out: its two controls go and its text stays as plain text in the link's character shape (`keep_text=False` removes the text too).
- `Hyperlink.text` (읽기·쓰기) → `str` — The text the link shows (`""` when the field's end is not in the same paragraph).
- `Hyperlink.to_dict()` → `dict[str, Any]` — `id`, `url` and `type`, the dict `paragraph.hyperlinks` gave before 7.0, and `text`.
- `Hyperlink.url` (읽기·쓰기) → `str` — The address the link opens.

### `hwpx.objects.InlineItem`

One piece of a run's content, in the order the file writes it (`run.content`).

필드: `kind`, `name`, `container`, `text`, `attributes`, `object`, `element`, `child_index`, `offset`

- `InlineItem.attribute(name, default=...)` → `str | None` — The value of the attribute *name* as written, *default* when the element has none.
- `InlineItem.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.LanguageFonts`

The face a run's text uses in each language block (`run.fonts`).

필드: `hangul`, `latin`, `hanja`, `japanese`, `other`, `symbol`, `user`

- `LanguageFonts.to_dict()` → `dict[str, str | None]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.LineNumberShape`

Represents `<hp:lineNumberShape>` — line-numbering display.

필드: `restart_type`, `count_by`, `distance`, `start_number`

### `hwpx.objects.LineSegment`

One line of a paragraph as it was last laid out and saved (`hp:lineseg`), as `paragraph.line_segments` reads it. Read only: values as the file stores them.

필드: `text_position`, `vertical_position`, `height`, `text_height`, `baseline`, `spacing`, `horizontal_position`, `width`, `flags`

- `LineSegment.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.LineSpacing`

A paragraph's line spacing (`paragraph.line_spacing`).

필드: `type`, `value`

- `LineSpacing.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.LineSpacingType`

How a paragraph's line spacing is measured (`hh:lineSpacing/@type`).

값: `PERCENT`, `FIXED`, `BETWEEN_LINES`, `AT_LEAST`

### `hwpx.objects.ListFormatResult`

The outcome of applying bullet/numbered formatting (`doc.styles.apply_list_format`).

필드: `formatted`, `paragraphs`, `kind`, `level`, `para_pr_id_ref`

- `ListFormatResult.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.MemoShape`

MemoShape(id: 'Optional[int]', width: 'Optional[int]', line_width: 'Optional[str]', line_type: 'Optional[str]', line_color: 'Optional[str]', fill_color: 'Optional[str]',…

필드: `id`, `width`, `line_width`, `line_type`, `line_color`, `fill_color`, `active_color`, `memo_type`, `attributes`

- `MemoShape.line_width_mm` (읽기) → `float | None` — The memo's line width in millimetres (`0.12` for `lineWidth="1"`), or `None`.
- `MemoShape.matches_id(memo_shape_id_ref)` → `bool` — Whether the id given names this definition. Ids are compared as text, and as numbers when both are numbers, so `"3"` and `3` both match.

### `hwpx.objects.MisplacedDefinitions`

One definition list whose ids are not its places: *ids* in list order, *first* the id its first place needs.

필드: `kind`, `ids`, `first`

- `MisplacedDefinitions.first_misplaced` (읽기) → `int` — The place (from 0) of the first definition whose id is not its place.
- `MisplacedDefinitions.sortable` (읽기) → `bool` — Whether the ids are whole numbers that run on from `first` with no gap, so that putting them in order would fix the list.

### `hwpx.objects.NoteShapeInfo`

How a section draws its footnotes or endnotes (`hp:footNotePr`/`hp:endNotePr`).

필드: `number_format`, `user_char`, `prefix`, `suffix`, `superscript`, `numbering`, `start`, `placement`, `beneath_text`, `separator`, `separator_length`, `between_notes`, `below_line`, `above_line`

- `NoteShapeInfo.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.NumberRestart`

A new-number control (`hp:newNum`): *kind*'s count restarts at *number*.

필드: `kind`, `number`, `paragraph`

- `NumberRestart.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.NumberingInfo`

A typed read of one `hh:numbering` (`doc.styles.numbering`), its levels in document order. A snapshot: later header edits do not show.

필드: `id`, `start`, `levels`

- `NumberingInfo.level(level)` → `NumberingLevel | None` — The level numbered *level* (1 is the first), or `None`.
- `NumberingInfo.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.NumberingLevel`

One level (`hh:paraHead`) of a numbering definition.

필드: `level`, `start`, `number_format`, `text`, `alignment`, `char_pr_id_ref`, `auto_indent`, `width_adjust`, `text_offset`, `text_offset_type`, `checkable`, `use_instance_width`

- `NumberingLevel.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.ObjectPlace`

One object of the whole document and where it sits (`doc.text.iter_objects()`).

필드: `object`, `kind`, `where`, `section`, `page_type`, `table`, `row`, `col`, `owner`, `depth`

- `ObjectPlace.offset` (읽기) → `int | None` — Where the object stands in the text of the paragraph holding it: `object.offset` (the characters before it, counted as `paragraph.text` counts).
- `ObjectPlace.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.ObjectPosition`

Where an object (picture, equation, shape, chart, table...) sits, as `obj.position` reads it.

필드: `treat_as_char`, `text_wrap`, `text_flow`, `horizontal_relative_to`, `vertical_relative_to`, `horizontal_alignment`, `vertical_alignment`, `horizontal_offset`, `vertical_offset`, `flow_with_text`, `allow_overlap`, `has_position`, `treat_as_char_written`

- `ObjectPosition.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.PageBorder`

A page border and fill (`hp:pageBorderFill`) for one kind of page.

필드: `page_type`, `border_fill_id_ref`, `text_border`, `header_inside`, `footer_inside`, `fill_area`, `offset_left`, `offset_right`, `offset_top`, `offset_bottom`

- `PageBorder.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.PageHiding`

A hide-on-this-page control (`hp:pageHiding`, 현재 쪽만 감추기).

필드: `header`, `footer`, `master_page`, `border`, `fill`, `page_num`, `paragraph`

- `PageHiding.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.PageMargins`

Page margins in millimetres, as measured by `doc.page.setup`.

필드: `left`, `right`, `top`, `bottom`, `header`, `footer`, `gutter`

- `PageMargins.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.PageNumberControl`

A page-number control (`hp:pageNum`, Hancom's 쪽 번호 매기기).

필드: `position`, `format_type`, `side_char`, `paragraph`

- `PageNumberControl.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.PageSetup`

The outcome of `doc.page.setup` — page size, margins, and columns, in mm.

필드: `page_size`, `margins`, `columns`, `units`

- `PageSetup.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.PageSize`

Page dimensions in millimetres, as measured by `doc.page.setup`.

필드: `width_mm`, `height_mm`, `orientation`

- `PageSize.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.ParagraphFormatResult`

The outcome of applying paragraph formatting (`doc.styles.apply_paragraph_format`).

필드: `formatted`, `paragraphs`, `units`

- `ParagraphFormatResult.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.ParagraphPlace`

One paragraph of the whole document and where it sits (`doc.text.iter_paragraphs()`).

필드: `paragraph`, `where`, `section`, `page_type`, `table`, `row`, `col`, `owner`, `depth`

- `ParagraphPlace.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.ParagraphProperty`

ParagraphProperty(id: 'Optional[int]', raw_id: 'Optional[str]', tab_pr_id_ref: 'Optional[int]', condense: 'Optional[int]', font_line_height: 'Optional[bool]', snap_to_gri…

필드: `id`, `raw_id`, `tab_pr_id_ref`, `condense`, `font_line_height`, `snap_to_grid`, `suppress_line_numbers`, `checked`, `alignment`, `heading`, `break_setting`, `margin`, `line_spacing`, `border`, `auto_spacing`, `version_switch`, `attributes`, `other_children`

- `ParagraphProperty.matches_id(para_pr_id_ref)` → `bool` — Whether the id given names this definition. Ids are compared as text, and as numbers when both are numbers, so `"3"` and `3` both match.

### `hwpx.objects.PictureGlow`

A glow around a picture: *color* (`#RRGGBB`), *alpha* (transparency, 0 opaque to 1 not drawn) and *radius* (how far it reaches out from the picture's edge, HWPUNIT).

필드: `color`, `alpha`, `radius`

### `hwpx.objects.PictureReflection`

A picture's reflection below it: *size* (how much of the picture it shows, over 0 to 1 of its height), *distance* (the gap below the picture, HWPUNIT), *alpha_start* and…

필드: `size`, `distance`, `alpha_start`, `alpha_end`, `blur`

### `hwpx.objects.PictureReplacement`

The outcome of swapping a body picture's image asset (`doc.media.replace_picture`).

필드: `picture`, `item_id`, `previous_item_id`, `removed_orphans`

- `PictureReplacement.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.PictureShadow`

A picture's shadow: *color* (`#RRGGBB`), *alpha* (transparency, 0 opaque to 1 not drawn), *blur* (how far its edge spreads, HWPUNIT), *direction* (degrees clockwise from…

필드: `color`, `alpha`, `blur`, `direction`, `distance`, `inside`

### `hwpx.objects.RadioButton`

A live view over one `<hp:radioBtn>` (라디오 단추) element.

- `RadioButton.caption` (읽기) → `str` — The control's caption text (`""` when it has none).
- `RadioButton.checked` (읽기·쓰기) → `bool` — Whether the button is selected (its `value` is `CHECKED`).
- `RadioButton.element` (읽기) → `Element` — The wrapped `<hp:checkBtn>` element — the escape hatch.
- `RadioButton.group` (읽기) → `str` — The button's group (`radioGroupName`); empty when it has none.
- `RadioButton.index` (읽기) → `int` — This check box's position among every check box in the document.
- `RadioButton.name` (읽기) → `str` — The control's `name` attribute (`""` when it has none).
- `RadioButton.offset` (읽기) → `int | None` — Where it stands in its paragraph's text: the number of characters before it, counted as `paragraph.text` counts (`None` when it is in no run of a paragraph).
- `RadioButton.paragraph` (읽기) → `Paragraph | None` — The paragraph hosting this check box, when it could be located.
- `RadioButton.section` (읽기) → `Section` — The section this check box lives in (its number: `doc.sections.index(cb.section)`).
- `RadioButton.value` (읽기) → `str` — The raw OWPML value token (`"CHECKED"` / `"UNCHECKED"`).

### `hwpx.objects.Ruby`

A live view over one 덧말 (`hp:dutmal`): text with a smaller text set over or under it.

- `Ruby.alignment` (읽기·쓰기) → `Alignment` — How the small text lines up with the text (`align`): an `hwpx.objects.Alignment`, `CENTER` (the schema default) when the file does not say.
- `Ruby.element` (읽기) → `Any` — The wrapped element — the escape hatch.
- `Ruby.paragraph` (읽기) → `Paragraph` — The paragraph holding it now (a table cell's, a text box's, a note's or a header's own paragraph when it sits there).
- `Ruby.position` (읽기·쓰기) → `str` — `"TOP"` (the small text over the text) or `"BOTTOM"` (under it), `posType`; `"TOP"`, the schema default, when the file does not say.
- `Ruby.remove(*, keep_text=...)` — Take the 덧말 away. Its text stays where it was as plain text in the run's character shape; `keep_text=False` takes the text away too. The paragraph is laid out again.
- `Ruby.ruby_text` (읽기·쓰기) → `str` — The small text (덧말, `hp:subText`).
- `Ruby.size_ratio` (읽기) → `int` — The small text's size in per cent of the text's (`szRatio`); 0 is Hancom's default.
- `Ruby.text` (읽기·쓰기) → `str` — The text the 덧말 is set over or under (본말, `hp:mainText`).
- `Ruby.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.RunStyle`

Represents the resolved character style applied to a run.

필드: `id`, `attributes`, `child_attributes`, `fonts`

- `RunStyle.color` (읽기) → `str | None` — The text colour (`textColor`).
- `RunStyle.emboss` (읽기) → `bool` — Whether the shape is embossed (`hh:emboss`, 양각).
- `RunStyle.engrave` (읽기) → `bool` — Whether the shape is engraved (`hh:engrave`, 음각).
- `RunStyle.font` (읽기) → `str | None` — The Hangul face of the shape (`fonts["HANGUL"]`).
- `RunStyle.matches(*, text_color=..., underline_type=..., underline_color=...)` → `bool` — Whether the shape has the given text colour (`color`), underline type and underline colour; one left as `None` matches any.
- `RunStyle.outline_type` (읽기) → `str | None` — The outline's type (`hh:outline/@type`), `None` without one.
- `RunStyle.size` (읽기) → `float | None` — The character size in points (`height` / 100), or `None` without one.
- `RunStyle.subscript` (읽기) → `bool` — Whether the shape is subscript (`hh:subscript`), as `run.subscript`.
- `RunStyle.superscript` (읽기) → `bool` — Whether the shape is superscript (`hh:supscript`), as `run.superscript`.
- `RunStyle.underline_color` (읽기) → `str | None` — The underline's colour (`hh:underline/@color`), `None` without one.
- `RunStyle.underline_type` (읽기) → `str | None` — The underline's type (`hh:underline/@type`: `NONE`, `BOTTOM` ...), `None` without one.

### `hwpx.objects.SectionGrid`

Represents `<hp:grid>` — line/character grid alignment.

필드: `line_grid`, `char_grid`, `wonggoji_format`

### `hwpx.objects.SectionVisibility`

Represents `<hp:visibility>` — first-page show/hide flags.

필드: `hide_first_header`, `hide_first_footer`, `hide_first_master_page`, `hide_first_page_num`, `hide_first_empty_line`, `show_line_number`, `border`, `fill`

### `hwpx.objects.StartNumbers`

Where a section's counts start (`hp:startNum`); 0 goes on from the section before.

필드: `page_starts_on`, `page`, `picture`, `table`, `equation`

- `StartNumbers.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.Style`

Style(id: 'Optional[int]', raw_id: 'Optional[str]', type: 'Optional[str]', name: 'Optional[str]', eng_name: 'Optional[str]', para_pr_id_ref: 'Optional[int]', char_pr_id_r…

필드: `id`, `raw_id`, `type`, `name`, `eng_name`, `para_pr_id_ref`, `char_pr_id_ref`, `next_style_id_ref`, `lang_id`, `lock_form`, `attributes`

- `Style.matches_id(style_id_ref)` → `bool` — Whether the id given names this definition. Ids are compared as text, and as numbers when both are numbers, so `"3"` and `3` both match.

### `hwpx.objects.SwitchChoice`

What an `hp:switch` written in a run holds (`run.content`'s `"switch"` piece `object`): the objects of its `hp:case` -- the form Hancom reads when it knows the namespace…

필드: `required_namespace`, `case`, `default`, `element`

- `SwitchChoice.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.TabDefinition`

A single `hh:tabPr` — a document-level tab-stop set a paragraph property references via `paraPr/@tabPrIDRef`.

필드: `id`, `raw_id`, `auto_tab_left`, `auto_tab_right`, `tab_stops`, `version_switch`

### `hwpx.objects.TableMapResult`

Collection of table metadata entries.

### `hwpx.objects.TableOfContents`

A live view over one table of contents (`<hp:fieldBegin type="TABLEOFCONTENTS">`, 차례).

- `TableOfContents.element` (읽기) → `Any` — The field's begin element (`hp:fieldBegin`).
- `TableOfContents.entries` (읽기) → `tuple[TocEntry, ...]` — The entries the table of contents holds now, as `TocEntry` values.
- `TableOfContents.hyperlink` (읽기) → `bool` — Whether the entries are links to their headings (`ContentsHyperlink`; on when the field does not say).
- `TableOfContents.leader` (읽기) → `str` — The tab leader before the page numbers (`"DASH"`, Hancom's dotted one, `"NONE"` …).
- `TableOfContents.levels` (읽기) → `int | None` — How many outline levels it collects; `None` when it does not say. Hancom writes it as `ContentsLevel` counted from 0 (its "3 수준" is 2), so this is that value plus one.
- `TableOfContents.lists` (읽기) → `tuple[str, ...] | None` — What Hancom collects when it builds the table (`ContentsMake`): `headings`, `tables`, `pictures`, `equations`; `None` when the command does not say.
- `TableOfContents.paragraph` (읽기) → `Any` — The paragraph holding the table's start (and its title).
- `TableOfContents.rebuild()` — Rewrite the heading entries from the outline paragraphs as they are now.
- `TableOfContents.refresh_on_open` (읽기·쓰기) → `bool` — Whether the field requests a refresh (`dirty`).
- `TableOfContents.remove()` — Take the table out: its title, entries and blocks go; what follows its end in that paragraph joins the paragraph it began in. That paragraph is laid out again.
- `TableOfContents.styles` (읽기) → `tuple[str, ...]` — The paragraph styles it collects (Hancom's 스타일로 모으기, `ContentsStyles`) as Hancom lists them -- the outline styles first when it collects outline paragraphs too;
- `TableOfContents.title` (읽기) → `str` — The title shown above the entries.
- `TableOfContents.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.TableWidthCheck`

Width limits and verdict for a proposed table grid, in HWPUNIT.

필드: `creation_width`, `minimum_widths`, `span_minimums`, `widths_preserved`, `spans_fit`

- `TableWidthCheck.fits` (읽기) → `bool` — Whether the grid is preserved and every merged cell has enough width.
- `TableWidthCheck.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.TextBlock`

One body or table-cell paragraph with its stable id.

필드: `id`, `location`, `paragraph`, `cell`

- `TextBlock.in_table` (읽기) → `bool` — Whether the block is inside a table cell.
- `TextBlock.text` (읽기) → `str` — The text of the block's paragraph.

### `hwpx.objects.TextBoxField`

A live view over one named text box -- a field for Hancom (`hp:drawText@name`).

- `TextBoxField.element` (읽기) → `Any` — The text box's `hp:drawText` element.
- `TextBoxField.name` (읽기) → `str` — The text box's `name` attribute (`""` when it has none).
- `TextBoxField.text` (읽기·쓰기) → `str` — The text inside the text box.
- `TextBoxField.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.TextChangeReport`

What `apply_text_changes` did with each id.

필드: `changed`, `unknown_ids`, `unchanged`, `rewritten`, `overflow`, `warnings`, `unmeasured`

- `TextChangeReport.ok` (읽기) → `bool` — `True` when every id was known and no cell is estimated to overflow. A cell whose room was not measured (`unmeasured`) does not make it false: it was not checked.
- `TextChangeReport.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.TextMatch`

One match of `doc.text.find()`: where it is and what it matched.

필드: `paragraph`, `start`, `end`, `text`, `groups`, `where`, `section`, `page_type`, `table`, `row`, `col`, `owner`, `depth`

- `TextMatch.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.TextOutline`

`list[dict]` of `{"id", "where", "text"}` items, plus paging facts.

- `TextOutline.to_text()` → `str` — One line per item — `[id] where: text` — the cheapest prompt form.

### `hwpx.objects.TocEntry`

One entry of a table of contents (차례), read as written.

필드: `text`, `level`, `page`, `target`, `paragraph`

- `TocEntry.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.TrackChange`

TrackChange(id: 'Optional[int]', raw_id: 'Optional[str]', change_type: 'Optional[str]', date: 'Optional[str]', author_id: 'Optional[int]', char_shape_id: 'Optional[int]',…

필드: `id`, `raw_id`, `change_type`, `date`, `author_id`, `char_shape_id`, `para_shape_id`, `hide`, `attributes`

- `TrackChange.matches_id(change_id_ref)` → `bool` — Whether the id given names this definition. Ids are compared as text, and as numbers when both are numbers, so `"3"` and `3` both match.

### `hwpx.objects.TrackChangeAuthor`

TrackChangeAuthor(id: 'Optional[int]', raw_id: 'Optional[str]', name: 'Optional[str]', mark: 'Optional[bool | int]', color: 'Optional[str]', attributes: 'Dict[str, str]'…

필드: `id`, `raw_id`, `name`, `mark`, `color`, `attributes`

- `TrackChangeAuthor.matches_id(author_id_ref)` → `bool` — Whether the id given names this definition. Ids are compared as text, and as numbers when both are numbers, so `"3"` and `3` both match.

### `hwpx.objects.TrackedChange`

One tracked-change (redline) header entry.

필드: `change_id`, `kind`, `author`, `date`, `paragraph`

- `TrackedChange.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.TrackedReplacement`

The delete+insert pair minted by `doc.tracking.replace`.

필드: `delete`, `insert`

- `TrackedReplacement.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.Units`

Self-describing measurement units for a result's numeric fields.

필드: `indent`, `paragraph_spacing`, `line_spacing`, `page`, `margins`, `columns_gap`

- `Units.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.objects.ValidationReport`

Aggregated result of validating an HWPX document against schemas.

필드: `validated_parts`, `issues`

- `ValidationReport.errors` (읽기) → `tuple[ValidationIssue, ...]` — The issues whose severity is `"error"`.
- `ValidationReport.ok` (읽기) → `bool` — OK when there are no hard errors. Schema lint warnings do not fail.
- `ValidationReport.warnings` (읽기) → `tuple[ValidationIssue, ...]` — The issues whose severity is `"warning"`.

(index-top)=
## 최상위 `hwpx`

`from hwpx import ...` 로 가져오는 이름이다.

- `hwpx.BytePreservingPatchResult` — BytePreservingPatchResult(data: 'bytes', applied: 'tuple[PatchApplied, ...]', skipped: 'tuple[PatchSkipped, ...]', changed_parts: 'tuple[str, ...]', byte_identical: 'bool…
- `hwpx.DEFAULT_NAMESPACES` (상수, `dict`)
- `hwpx.DOC_DIFF_REPORT_VERSION` (상수, `str`)
- `hwpx.EditorOpenSafetyReport` — Combined checks used before handing a saved HWPX to an editor.
- `hwpx.FoundElement` — Location information for an XML element that matched a query.
- `hwpx.Hwp5ConversionWarning` — Opening an `.hwp` left content out of the document model.
- `hwpx.Hwp5Error` — An HWP 5.0 document cannot be read or written.
- `hwpx.HwpxError` — Base for structured, fail-closed python-hwpx errors.
- `hwpx.HwpxPackage` — Represents an HWPX package backed by an Open Packaging Convention container.
- `hwpx.MutationReport` — The `hwpx.mutation-report/v1` receipt for one save.
- `hwpx.ObjectFinder` — Perform element searches across the XML payload in an HWPX document.
- `hwpx.PackageValidationReport` — PackageValidationReport(checked_parts: 'tuple[str, ...]', issues: 'tuple[PackageValidationIssue, ...]')
- `hwpx.ParagraphInfo` — Container describing a paragraph extracted from a section.
- `hwpx.ParagraphTextPatch` — ParagraphTextPatch(section_path: 'str', paragraph_index: 'int', text: 'str')
- `hwpx.PatchApplied` — PatchApplied(section_path: 'str', paragraph_index: 'int', original_text: 'str', replacement_text: 'str')
- `hwpx.PatchSkipped` — PatchSkipped(section_path: 'str', paragraph_index: 'int', reason: 'str')
- `hwpx.PreservationDowngradeError` — Raised when a requested preservation grade is not achieved and `fallback="error"` — before any output is written (specs/032 §1).
- `hwpx.QualityPolicy` — How strict the gate is. Defaults = aspirational docx-grade (plan Appendix A).
- `hwpx.SavePipeline` — Runs the quality gate over output bytes and performs the atomic write.
- `hwpx.SectionInfo` — Metadata for a section XML file bundled within an HWPX document.
- `hwpx.TextExtractor` — High level helper that walks through sections and paragraphs.
- `hwpx.VisualCompleteReport` — The single shape every SavePipeline write returns (plan Appendix A).
- `hwpx.diff_paragraphs(old_paragraphs, new_paragraphs)` — Return LCS-aligned paragraph changes.
- `hwpx.doc_diff(old_source, new_source)` — Return a paragraph diff report for two documents or paragraph sources.
- `hwpx.paragraph_patch(source, patches, *, output_path=...)` — Patch paragraph text through byte-offset splices.
- `hwpx.validate_editor_open_safety(source)` — Return package/document/reopen evidence for editor-open-safe handoff.
- `hwpx.validate_package(source)` — Check an HWPX file as a package, without opening it as a document: the ZIP archive itself (integrity, safety limits) and the parts a package must have.

(index-modules)=
## 하위 모듈

모듈 경로로 가져오는 이름 가운데 약속인 것이다.

### 모듈 `hwpx.tools.exporter`

### `hwpx.tools.exporter.ListLabels`

The label Hancom draws before each numbered, outline and bullet paragraph of a document.

- `ListLabels.__init__(document)`
- `ListLabels.kind(paragraph)` → `str | None` — `"NUMBER"`, `"OUTLINE"` or `"BULLET"` for a paragraph its shape numbers, else `None`.
- `ListLabels.label(paragraph)` → `str` — The label Hancom draws before *paragraph*, `""` when it has none.

- `hwpx.tools.exporter.NUMBER_TEXT_FORMATS` (상수, `frozenset`)

### `hwpx.tools.exporter.NoteLabels`

The number Hancom gives each foot and end note of a document, as it draws it.

- `NoteLabels.__init__(document)`
- `NoteLabels.label(note)` → `str` — The number of *note* (`paragraph.footnotes[i]`, `paragraph.endnotes[i]` or the `hp:footNote`/`hp:endNote` element), `""` when it is not a note of the document.

- `hwpx.tools.exporter.number_text(value, number_format=...)` → `str | None` — *value* written in Hancom number format *number_format*, as Hancom draws it.

- `hwpx.tools.exporter.table_grid_text(table, *, tab_token=...)` → `tuple[tuple[str, ...], ...]` — The text of each cell of *table* on the table's column grid, row by row.

### 모듈 `hwpx.oxml.run`

- `hwpx.oxml.run.HwpxOxmlRun` — `hwpx.model.Run` 와 같은 객체.

- `hwpx.oxml.run.text_element_content(element, *, tab_token=...)` → `str` — The text of an `hp:t` element as Hancom shows it.

### 모듈 `hwpx.oxml.paragraph_heading`

- `hwpx.oxml.paragraph_heading.heading_outline_level(para_pr)` → `int | None` — The outline level (1 to 10) paragraph shape *para_pr* gives its paragraphs, or `None`.

- `hwpx.oxml.paragraph_heading.outline_style_level(name)` → `int | None` — The outline level of a style named *name*: 3 for `개요 3` or `Outline 3`, else `None`.

- `hwpx.oxml.paragraph_heading.paragraph_heading(para_pr)` → `Any | None` — The `hh:heading` of paragraph shape *para_pr*: its own, else the one an `hp:switch` holds (in its `hp:case`, else in its `hp:default`).

### 모듈 `hwpx.oxml.hyperlink_form`

- `hwpx.oxml.hyperlink_form.hyperlink_target(field_begin)` → `str` — Where a HYPERLINK `fieldBegin` points: `Path`, else `Command`, else `@name`.

### 모듈 `hwpx.oxml.table_sizes`

- `hwpx.oxml.table_sizes.cell_margins_of(cell_element, table_element)` → `CellMargins | None` — The effective inner margins of a raw `hp:tc` element, in HWPUNIT.

### 모듈 `hwpx.oxml.section_format`

- `hwpx.oxml.section_format.PAGE_LANDSCAPE` (상수, `str`)

- `hwpx.oxml.section_format.PAGE_PORTRAIT` (상수, `str`)

### 모듈 `hwpx.oxml.utils`

- `hwpx.oxml.utils.LINE_WIDTHS_MM` (상수, `tuple`)

### 모듈 `hwpx.oxml.shape_position`

- `hwpx.oxml.shape_position.LINE_WIDTH_UNITS_PER_MM` (상수, `int`)

- `hwpx.oxml.shape_position.line_width_mm_for_units(units)` → `float` — The mm that `line_width_units` turns back into exactly *units* (HWPUNIT, an int or a string of one): `(units + 0.5) / 283`, so `line_width_units(line_width_mm_for_units(n…

- `hwpx.oxml.shape_position.line_width_units(line_width_mm)` → `int` — A picture's or drawing shape's line width in mm (`line_width_mm`) as the HWPUNIT `hp:lineShape/@width` holds: counted at `LINE_WIDTH_UNITS_PER_MM` per mm and cut to a who…

### 모듈 `hwpx.oxml.namespaces`

- `hwpx.oxml.namespaces.HC` (상수, `str`)

- `hwpx.oxml.namespaces.HH` (상수, `str`)

- `hwpx.oxml.namespaces.HP` (상수, `str`)

- `hwpx.oxml.namespaces.HS` (상수, `str`)

- `hwpx.oxml.namespaces.OPF_NS` (상수, `str`)

- `hwpx.oxml.namespaces.qn(family, local_name, *, version=...)` → `str` — Return an ElementTree qualified name for *local_name*.

- `hwpx.oxml.namespaces.tag_local_name(tag)` → `str` — Return the local-name component from an XML tag.

### 모듈 `hwpx.opc.security`

### `hwpx.opc.security.ArchiveReader`

One ZIP archive from outside, read under one budget.

- `ArchiveReader.__init__(source, *, limits=..., duplicates=...)`
- `ArchiveReader.bytes_read` (읽기) → `int` — Uncompressed bytes read so far, the amount the running total is charged with.
- `ArchiveReader.close()` — Close the ZIP file if this reader opened it; a file handed in open is left open.
- `ArchiveReader.info(name)` → `ZipInfo` — The `ZipInfo` of the member *name*; a name that is not in the archive raises `HwpxLookupError` (a `KeyError`).
- `ArchiveReader.infos()` → `list[ZipInfo]` — The `ZipInfo` each name reads from (its last entry), in the order of `names`.
- `ArchiveReader.limits` (읽기) → `ZipGuardLimits` — The size and count limits this reader enforces.
- `ArchiveReader.names()` → `list[str]` — Member names (directories left out), each once, in the order they first appear.
- `ArchiveReader.read(member, *, limit=...)` → `bytes` — Inflate one member, charging what arrives to the archive's running total.
- `ArchiveReader.read_all(names=...)` → `dict[str, bytes]` — Read every member (or those of *names* the archive holds), under the one running total.
- `ArchiveReader.verify(member)` — Inflate one member to its end without keeping it, so `zipfile` checks its CRC.
- `ArchiveReader.zipfile` (읽기) → `ZipFile` — The underlying `ZipFile`, for metadata (`infolist`) and for copying entries out.

### `hwpx.opc.security.HwpxSecurityError`

Raised when an HWPX input exceeds safe parsing limits (`code="open-input-unsafe"`).

- `HwpxSecurityError.__init__(message, *, code=..., context=..., suggestion=...)`
- `HwpxSecurityError.default_code` (`attribute`)
- `HwpxSecurityError.to_dict()` → `dict[str, Any]` — The structured envelope: `code` / `message` / `context` / `suggestion`.

- `hwpx.opc.security.MAX_XML_BYTES` (상수, `int`)

- `hwpx.opc.security.MAX_XML_DEPTH` (상수, `int`)

- `hwpx.opc.security.MAX_ZIP_COMPRESSION_RATIO` (상수, `float`)

- `hwpx.opc.security.MAX_ZIP_ENTRIES` (상수, `int`)

- `hwpx.opc.security.MAX_ZIP_MEMBER_BYTES` (상수, `int`)

- `hwpx.opc.security.MAX_ZIP_MIMETYPE_BYTES` (상수, `int`)

- `hwpx.opc.security.MAX_ZIP_SMALL_PART_BYTES` (상수, `int`)

- `hwpx.opc.security.MAX_ZIP_TOTAL_UNCOMPRESSED_BYTES` (상수, `int`)

### `hwpx.opc.security.ZipGuardLimits`

ZipGuardLimits(max_entries: 'int' = 4096, max_member_bytes: 'int' = 134217728, max_total_uncompressed_bytes: 'int' = 536870912, max_compression_ratio: 'float' = 1100.0)

필드: `max_entries`, `max_member_bytes`, `max_total_uncompressed_bytes`, `max_compression_ratio`

- `hwpx.opc.security.guard_xml_bytes(payload, *, part_name=..., max_xml_bytes=...)` — Reject XML payloads that should never be parsed from an HWPX package.

- `hwpx.opc.security.guard_xml_depth(root, *, part_name=..., max_depth=...)` — Reject extremely deep XML trees after parsing.

- `hwpx.opc.security.guard_zip_file(zf, *, limits=...)` — Validate ZIP metadata before reading member payloads.

- `hwpx.opc.security.parse_xml_stdlib(payload, *, part_name=...)` → `Element` — Parse XML with stdlib ElementTree after applying HWPX safety guards.

- `hwpx.opc.security.read_member(zf, member, *, limit=...)` → `bytes` — Read one ZIP member without trusting the size it declares.

- `hwpx.opc.security.read_zip_members(zf, *, limits=..., names=...)` → `dict[str, bytes]` — Read members with per-member and cumulative bounds on what is produced.

### 모듈 `hwpx.form_fit`

### `hwpx.form_fit.FitEngine`

Applies a `FitPolicy` to a value/slot, yielding a `FitResult`.

- `FitEngine.fit(value, slot, policy=..., *, field_id=...)` → `FitResult` — Decide how *value* fits *slot* under *policy*, without changing a document.

### `hwpx.form_fit.FitPolicy`

The fit decision rule for one value (plan Appendix A).

필드: `mode`, `max_lines`, `min_font_pt`, `max_font_pt`, `allow_row_expand`, `overflow`

- `FitPolicy.effective_max_lines` (읽기) → `int` — Resolve `max_lines` to a concrete cap for measurement.
- `FitPolicy.keep()` → `FitPolicy` — Insert verbatim; measure and report but never reshape.
- `FitPolicy.may_shrink` (읽기) → `bool` — Whether the policy's mode lets the text be made smaller (`shrink`, `wrap_then_shrink`).
- `FitPolicy.may_wrap` (읽기) → `bool` — Whether the policy's mode lets the text wrap onto more lines (`wrap`, `wrap_then_shrink`, `expand_row`).
- `FitPolicy.with_(**changes)` → `FitPolicy` — A copy of the policy with the given fields changed.

### `hwpx.form_fit.FitResult`

Outcome of fitting one value into one slot (plan Appendix A).

필드: `ok`, `value`, `applied_value`, `applied_style_changes`, `lines`, `font_pt`, `overflow_detected`, `truncated`, `confidence`, `warnings`, `errors`, `field_id`

- `FitResult.style_changed` (읽기) → `bool` — Whether fitting changed any character or paragraph style (`applied_style_changes` is not empty).
- `FitResult.suggested_retry()` → `dict[str, Any] | None` — A structured hint a model can act on after a hard overflow.
- `FitResult.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.form_fit.SlotMetrics`

Geometry of the box a value must fit into (HWPUNIT + points).

필드: `available_width`, `font_pt`, `max_lines`, `raw_width`, `source`, `available_height`, `line_spacing_ratio`, `inline_object_width`, `inline_object_count`, `height_unavailable`, `text_style`, `line_width`, `min_line_width`, `line_spacing`, `font_line`, `vertical_text`

- `SlotMetrics.capacity` (읽기) → `float` — `available_width * max_lines`: the total line width the slot offers.
- `SlotMetrics.height_lines(font_pt=...)` → `int | None` — Expected vertical line budget at *font_pt* (declared/default pitch).
- `SlotMetrics.height_lines_optimistic(font_pt=...)` → `int | None` — Most-generous vertical budget (tightest plausible pitch).
- `SlotMetrics.line_height(font_pt=...)` → `float` — Expected per-line vertical advance in HWPUNIT at *font_pt*.
- `SlotMetrics.line_size(font_pt=...)` → `float` — How tall one line is at *font_pt* (HWPUNIT): the size, or with `font_line` the height the slot's face gives a line of that size (`font_line_height`;

### `hwpx.form_fit.TextStyle`

Character and paragraph settings Hancom lays a line out with.

필드: `ratio`, `spacing`, `use_font_space`, `break_latin_word`, `break_non_latin_word`, `condense`, `indent`, `margin_left`, `margin_right`, `space_before`, `hangul_advance`, `glyph_face`, `hangul_face`, `latin_face`, `symbol_face`, `scripts`, `head`, `head_hangs`, `tab_stop`, `tab_stops`, `auto_tab_left`, `auto_tab_right`, `bold`, `italic`, `auto_space_latin`, `auto_space_digit`, `script_size`, `script_sizes`, `line_wrap`

- `hwpx.form_fit.char_advance(ch, font_pt, style=...)` → `float` — Advance of *ch* at *font_pt*, in HWPUNIT.

- `hwpx.form_fit.estimate_text_width(text, font_pt, style=...)` → `float` — Conservative single-line width of *text* at *font_pt*, in HWPUNIT.

- `hwpx.form_fit.indented_widths(line, style)` → `tuple[float, float]` — The room of a paragraph's first line and of its other lines, *line* wide inside its margins: less the first-line indent (a hanging one comes off the other lines) and the…

- `hwpx.form_fit.resolve_slot_metrics(cell, document, *, max_lines=..., font_pt=..., safety=...)` → `SlotMetrics` — Build `SlotMetrics` from a live table cell.

- `hwpx.form_fit.text_style_from_refs(document, para_pr_id_ref, char_pr_id_refs, label=..., end_char_pr_id_ref=...)` → `TextStyle` — Hancom layout settings of a paragraph shape and the first resolvable character shape among *char_pr_id_refs*;

### 모듈 `hwpx.equation`

- `hwpx.equation.EQEDIT_MATHML_OPERATOR_COMMANDS` (상수, `frozenset`)

### `hwpx.equation.EquationConversionError`

Raised when an EqEdit script cannot be converted to LaTeX.

- `EquationConversionError.__init__(message, *, code=..., context=..., suggestion=...)`
- `EquationConversionError.default_code` (`attribute`)
- `EquationConversionError.to_dict()` → `dict[str, Any]` — The structured envelope: `code` / `message` / `context` / `suggestion`.

### `hwpx.equation.UnsupportedLatexError`

Raised when a LaTeX fragment uses commands outside the verified set.

- `UnsupportedLatexError.__init__(message, *, code=..., context=..., suggestion=...)`
- `UnsupportedLatexError.default_code` (`attribute`)
- `UnsupportedLatexError.to_dict()` → `dict[str, Any]` — The structured envelope: `code` / `message` / `context` / `suggestion`.

- `hwpx.equation.eqedit_to_latex(script)` → `str` — Convert an EqEdit `<hp:script>` string to a LaTeX fragment.

- `hwpx.equation.estimate_equation_size(script, *, font_size=...)` → `tuple[int, int]` — `(width, height)` in HWPUNIT for `<hp:sz>`, measured from the script's structure at *font_size* (pt, as `paragraph.add_equation(font_size=)` takes it;

- `hwpx.equation.latex_to_eqedit(latex)` → `str` — Convert a LaTeX math fragment to an EqEdit `<hp:script>` string.

### 모듈 `hwpx.errors`

- `hwpx.errors.ERROR_CODES` (상수, `dict`)

- `hwpx.errors.ERROR_CODE_DOMAINS` (상수, `frozenset`)

- `hwpx.errors.GRANDFATHERED_CODES` (상수, `frozenset`)

### `hwpx.errors.Hwp5ConversionWarning`

Opening an `.hwp` left content out of the document model.

### `hwpx.errors.Hwp5Error`

An HWP 5.0 document cannot be read or written.

- `Hwp5Error.__init__(message, *, code=..., context=..., suggestion=...)`
- `Hwp5Error.default_code` (`attribute`)
- `Hwp5Error.to_dict()` → `dict[str, Any]` — The structured envelope: `code` / `message` / `context` / `suggestion`.

### `hwpx.errors.HwpxAttributeError`

A name the object no longer has: a 6.x name 7.0 renamed or removed — the `HwpxDocument` root names 6.0 had moved into the namespaces (`doc.set_header_text` → `doc.page.se…

- `HwpxAttributeError.__init__(message, *, code=..., context=..., suggestion=...)`
- `HwpxAttributeError.default_code` (`attribute`)
- `HwpxAttributeError.to_dict()` → `dict[str, Any]` — The structured envelope: `code` / `message` / `context` / `suggestion`.

### `hwpx.errors.HwpxEncryptionError`

A password-protected HWPX could not be decrypted.

- `HwpxEncryptionError.__init__(message, *, code=..., context=..., suggestion=...)`
- `HwpxEncryptionError.default_code` (`attribute`)
- `HwpxEncryptionError.to_dict()` → `dict[str, Any]` — The structured envelope: `code` / `message` / `context` / `suggestion`.

### `hwpx.errors.HwpxError`

Base for structured, fail-closed python-hwpx errors.

- `HwpxError.__init__(message, *, code=..., context=..., suggestion=...)`
- `HwpxError.default_code` (`attribute`)
- `HwpxError.to_dict()` → `dict[str, Any]` — The structured envelope: `code` / `message` / `context` / `suggestion`.

### `hwpx.errors.HwpxIndexError`

An index (table, cell, picture, paragraph, section) out of range, as a structured error.

- `HwpxIndexError.__init__(message, *, code=..., context=..., suggestion=...)`
- `HwpxIndexError.default_code` (`attribute`)
- `HwpxIndexError.to_dict()` → `dict[str, Any]` — The structured envelope: `code` / `message` / `context` / `suggestion`.

### `hwpx.errors.HwpxLookupError`

A named or indexed thing (style, section, paragraph, field…) is absent.

- `HwpxLookupError.__init__(message, *, code=..., context=..., suggestion=...)`
- `HwpxLookupError.default_code` (`attribute`)
- `HwpxLookupError.to_dict()` → `dict[str, Any]` — The structured envelope: `code` / `message` / `context` / `suggestion`.

### `hwpx.errors.HwpxStateError`

The document is not in a state where the operation is meaningful.

- `HwpxStateError.__init__(message, *, code=..., context=..., suggestion=...)`
- `HwpxStateError.default_code` (`attribute`)
- `HwpxStateError.to_dict()` → `dict[str, Any]` — The structured envelope: `code` / `message` / `context` / `suggestion`.

### `hwpx.errors.HwpxTypeError`

An argument's *type* is not one the operation accepts.

- `HwpxTypeError.__init__(message, *, code=..., context=..., suggestion=...)`
- `HwpxTypeError.default_code` (`attribute`)
- `HwpxTypeError.to_dict()` → `dict[str, Any]` — The structured envelope: `code` / `message` / `context` / `suggestion`.

### `hwpx.errors.HwpxValueError`

An argument's *value* is not usable for the requested operation.

- `HwpxValueError.__init__(message, *, code=..., context=..., suggestion=...)`
- `HwpxValueError.default_code` (`attribute`)
- `HwpxValueError.to_dict()` → `dict[str, Any]` — The structured envelope: `code` / `message` / `context` / `suggestion`.

- `hwpx.errors.RENAMED_CODES` (상수, `dict`)

### `hwpx.errors.ReplaceScopeWarning`

`doc.text.replace` left matches outside its default scope.

### `hwpx.errors.SaveError`

A save (`doc.save` / `doc.to_bytes`) failed closed before writing any output.

- `SaveError.__init__(message, *, code=..., context=..., suggestion=...)`
- `SaveError.default_code` (`attribute`)
- `SaveError.report` (`attribute`)
- `SaveError.to_dict()` → `dict[str, Any]` — The structured envelope: `code` / `message` / `context` / `suggestion`.

### `hwpx.errors.SaveTargetError`

Saving could not write the target file: no permission (read-only, or open in another program), a missing folder, or a folder at the path.

- `SaveTargetError.__init__(message, *, code=..., context=..., suggestion=...)`
- `SaveTargetError.default_code` (`attribute`)
- `SaveTargetError.to_dict()` → `dict[str, Any]` — The structured envelope: `code` / `message` / `context` / `suggestion`.

### `hwpx.errors.UnknownNameWarning`

A value was assigned to a name a paragraph, run, table, cell or object does not have.

### 모듈 `hwpx.write_only`

### `hwpx.write_only.WriteOnlyCell`

One cell of `WriteOnlyDocument.add_table` that is more than its text.

필드: `text`, `char_pr_id_ref`, `para_pr_id_ref`, `border_fill_id_ref`, `col_span`, `row_span`, `vertical_alignment`

### `hwpx.write_only.WriteOnlyDocument`

A document that is only added to and saved (see `hwpx.write_only`).

- `WriteOnlyDocument.__init__(base=...)`
- `WriteOnlyDocument.add_heading(text=..., level=..., *, page_break=...)` — Add a heading of outline *level* 1 to 10, as `HwpxDocument.add_heading` does.
- `WriteOnlyDocument.add_paragraph(text=..., *, style=..., para_pr_id_ref=..., char_pr_id_ref=..., page_break=...)` — Add a paragraph: `HwpxDocument.add_paragraph` with `inherit_style=False`. `"\t"` and `"\n"` become a tab and a line break. *page_break* starts it on a new page.
- `WriteOnlyDocument.add_table(rows, *, column_widths=..., width=..., header_rows=..., border_fill_id_ref=..., treat_as_char=..., page_split=...)` — Add a table of *rows*, each a sequence of `str` or `WriteOnlyCell`. *rows* may be a generator: it is read once. When it raises, or a row does not fit, nothing is added.
- `WriteOnlyDocument.base` (읽기) → `HwpxDocument` — The ordinary document that gives the styles, the page and what comes before the report. Do not remove a definition the report uses: the save is refused then.
- `WriteOnlyDocument.save(target)` — Write the HWPX file to *target*, a path or a binary stream. A file already at the path is replaced only once the new one passed its checks.
- `WriteOnlyDocument.to_bytes()` → `bytes` — The HWPX file as bytes, checked as `HwpxDocument.to_bytes` checks its own.

### 모듈 `hwpx.body_patch`

- `hwpx.body_patch.apply_body_ops(source, ops, *, output_path=..., dry_run=..., partial=...)` → `BodyOpsResult` — 섹션 직속 문단 op들을 바이트보존으로 적용한다 (모듈 docstring 참조).

- `hwpx.body_patch.direct_paragraph_spans(section_xml)` → `list[tuple[int, int]]` — 섹션 직속 `<hp:p>` 블록들의 (start, end) — 중첩(셀 내부) 문단 제외.

- `hwpx.body_patch.recolor_runs_by_color(source, from_hexes, to_color, *, output_path=..., dry_run=...)` → `BodyOpsResult` — 문서 전체(셀 포함)에서 지정 색(정확 hex)의 run을 to_color로 재색.

- `hwpx.body_patch.strip_runs_by_color(source, hex_colors, *, output_path=..., dry_run=...)` → `BodyOpsResult` — 문서 전체(셀 내부 포함)에서 지정 색의 run 텍스트를 비운다(런 구조 유지).

### 모듈 `hwpx.capabilities`

- `hwpx.capabilities.contract_document(name)` → `str` — 패키지에 동봉된 계약 문서(markdown 원문)를 돌려준다.

- `hwpx.capabilities.contract_json_schema(name)` → `dict[str, Any]` — 계약 스키마를 이름으로 돌려준다(라이브 빌드 — 파일 박제 없음).

- `hwpx.capabilities.find_names(query, *, limit=...)` → `list[str]` — Search the public names for *query* and return the matching lines, best first.

- `hwpx.capabilities.task_example(task)` → `dict[str, str]` — The example for one task: its complete `code` and what it needs and does not do.

- `hwpx.capabilities.task_examples(query=...)` → `list[str]` — Names of the common tasks this install has an example for, e.g. `"edit-table-cell"`.

### 모듈 `hwpx.form_fit.apply`

- `hwpx.form_fit.apply.fit_cell_text(cell, value, policy, *, document=..., ledger=..., part_name=..., field_id=..., preserve_format=...)` → `FitResult` — Measure, decide, and apply *value* to *cell* under *policy*.

### 모듈 `hwpx.form_fit.measure`

- `hwpx.form_fit.measure.Confidence` (형식 별칭) — 다음 값 가운데 하나: 'high', 'low'

- `hwpx.form_fit.measure.DEFAULT_LINE_SPACING_RATIO` (상수, `float`)

- `hwpx.form_fit.measure.DEFAULT_SAFETY` (상수, `float`)

- `hwpx.form_fit.measure.GROSS_ROW_GROWTH_FACTOR` (상수, `float`)

- `hwpx.form_fit.measure.MIN_LINE_SPACING_RATIO` (상수, `float`)

- `hwpx.form_fit.measure.MIN_ROW_GROWTH_LINES` (상수, `int`)

### `hwpx.form_fit.measure.Measurement`

Verdict of measuring a value against a `SlotMetrics`.

필드: `width`, `lines`, `fits`, `confidence`, `ratio`, `band`, `notes`

- `Measurement.overflow` (읽기) → `bool` — The opposite of `fits`.
- `Measurement.to_dict()` → `dict[str, object]` — This value as a plain `dict`, for JSON output.

- `hwpx.form_fit.measure.SlotMetrics` — `hwpx.form_fit.SlotMetrics` 와 같은 객체.

- `hwpx.form_fit.measure.char_advance` — `hwpx.form_fit.char_advance` 와 같은 객체.

- `hwpx.form_fit.measure.classify_char(ch)` → `str` — Bucket *ch* into an advance class (see `_ADVANCE_EM`).

- `hwpx.form_fit.measure.estimate_lines(text, available_width, font_pt, style=...)` → `int` — Greedy line count for *text* in a slot *available_width* wide (HWPUNIT).

- `hwpx.form_fit.measure.estimate_text_width` — `hwpx.form_fit.estimate_text_width` 와 같은 객체.

- `hwpx.form_fit.measure.glyph_advance_em(face, ch)` → `float | None` — Design advance of *ch* in *face* in em, or `None` when not listed.

- `hwpx.form_fit.measure.measure(value, slot)` → `Measurement` — Measure *value* against *slot* and judge fit + confidence.

- `hwpx.form_fit.measure.resolve_slot_metrics` — `hwpx.form_fit.resolve_slot_metrics` 와 같은 객체.

### 모듈 `hwpx.form_fit.policy`

- `hwpx.form_fit.policy.FitMode` (형식 별칭) — 다음 값 가운데 하나: 'keep', 'wrap', 'shrink', 'wrap_then_shrink', 'expand_row', 'truncate_with_report', 'fail_on_overflow'

- `hwpx.form_fit.policy.FitPolicy` — `hwpx.form_fit.FitPolicy` 와 같은 객체.

- `hwpx.form_fit.policy.OverflowAction` (형식 별칭) — 다음 값 가운데 하나: 'fail', 'warn', 'truncate'

### 모듈 `hwpx.form_fit.report`

- `hwpx.form_fit.report.FIELD_OVERFLOW` (상수, `str`)

- `hwpx.form_fit.report.FitResult` — `hwpx.form_fit.FitResult` 와 같은 객체.

- `hwpx.form_fit.report.to_form_report(results)` → `FormReport` — Fold *results* into the quality-layer `FormReport` (one-gate report).

### 모듈 `hwpx.layout`

- `hwpx.layout.lint_layout(data, *, ledger=..., form=..., document=..., overflow_policy=..., check_overflow=..., required_fields=...)` → `LayoutLintReport` — Run the renderer-less layout smoke over serialized HWPX *data*.

### 모듈 `hwpx.mutation_report`

### `hwpx.mutation_report.ChangedPart`

One part whose uncompressed payload changed on this save.

필드: `path`, `reason`, `ranges`

- `ChangedPart.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

- `hwpx.mutation_report.MutationReport` — `hwpx.MutationReport` 와 같은 객체.

### `hwpx.mutation_report.PreservationCounts`

Verified-vs-changed tally for one preservation layer.

필드: `verified`, `changed`

- `PreservationCounts.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### `hwpx.mutation_report.PreservationSummary`

The three separated preservation guarantees (specs/032 §2).

필드: `untouched_part_payloads`, `untouched_local_zip_records`, `whole_package_identical`, `zip_records_rewritten`, `output_read_back`

- `PreservationSummary.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

- `hwpx.mutation_report.member_diff_bytes(before, after)` → `dict[str, Any]` — Diff two HWPX archives at uncompressed-member level, fail-soft on bad ZIPs.

- `hwpx.mutation_report.verification_from_open_safety(open_safety, *, visual=...)` → `VerificationSummary` — Project the byte-splice family's `open_safety` dict onto a summary.

- `hwpx.mutation_report.visual_value_from_status(status)` → `VerificationValue` — Map a `VisualCompleteReport` tri-state to a verification value.

### 모듈 `hwpx.oxml.objects`

- `hwpx.oxml.objects.wrap_object(element, paragraph)` → `ParagraphObject` — The model object for *element*, an object in *paragraph*: a table, picture, equation, drawing shape or other placed object.

### 모듈 `hwpx.patch`

- `hwpx.patch.paragraph_chunks(section)` → `list[bytes]` — Return paragraph XML chunks in document order, including nested cells.

- `hwpx.patch.paragraph_patch` — `hwpx.paragraph_patch` 와 같은 객체.

- `hwpx.patch.rewrite_package_parts(source, replacements)` → `bytes` — Rewrite selected ZIP members while preserving names and ZipInfo metadata.

### 모듈 `hwpx.plan`

### `hwpx.plan.PlanValidationError`

계획이 실행 자격을 얻지 못했다 — 어떤 파일도 읽거나 쓰기 전에 거부된다.

- `PlanValidationError.__init__(message, *, code=..., context=..., suggestion=...)`
- `PlanValidationError.default_code` (`attribute`)
- `PlanValidationError.to_dict()` → `dict[str, Any]` — The structured envelope: `code` / `message` / `context` / `suggestion`.

- `hwpx.plan.apply_edit_plan(plan, *, dry_run=..., journal_path=...)` → `PlanReport` — 편집 계획을 검증하고 실행한다. 반환은 `hwpx.plan-report/v1`.

### 모듈 `hwpx.quality.rendering`

### `hwpx.quality.rendering.EditMask`

Normalized allowed-change regions, keyed by 0-based page index.

필드: `regions`

- `EditMask.is_empty` (읽기) → `bool` — Whether the mask has no region on any page.
- `EditMask.rects_for(page, width, height)` → `list[PixelRect]` — Return this page's mask rectangles in pixel coordinates.
- `EditMask.single(page, rect)` → `EditMask` — Convenience: a mask with one rectangle on one page.

### `hwpx.quality.rendering.RenderBackend`

Injected visual-verification backend used by `SavePipeline`.

- `RenderBackend.__init__(args, **kwargs)`
- `RenderBackend.available()` → `bool` — Return whether this backend can perform a real render now.
- `RenderBackend.check(before_hwpx, after_hwpx, *, edit_mask=..., diff_eps=..., dpi=..., work_dir=..., keep_artifacts=...)` → `VisualReport` — Render and judge one output without exposing transport details.

### `hwpx.quality.rendering.VisualReport`

Renderer-neutral judgement for a before/after or single-document check.

필드: `ok`, `render_checked`, `original_render`, `output_render`, `diff_image`, `unexpected_diff_outside_mask`, `overlap_detected`, `overflow_detected`, `table_break_detected`, `page_count_changed`, `warnings`, `errors`, `max_diff_ratio`, `before_page_count`, `after_page_count`

- `VisualReport.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

### 모듈 `hwpx.table_patch`

### `hwpx.table_patch.ResolvedCellTarget`

One non-mutating, merge-aware table-cell locator resolution.

필드: `section_path`, `table_index`, `logical_row`, `logical_col`, `row`, `col`

- `ResolvedCellTarget.to_dict()` → `dict[str, Any]` — This value as a plain `dict`, for JSON output.

- `hwpx.table_patch.apply_table_ops(source, ops, *, output_path=..., dry_run=..., partial=...)` → `CellFillResult` — Apply structure ops (then cell fills) to a document, byte-region splicing each changed table back so untouched bytes stay identical.

- `hwpx.table_patch.build_grid(table)` → `tuple[dict[tuple[int, int], _Cell], GridReport]` — Expand merged cells into a logical grid and check it (FR-004).

- `hwpx.table_patch.cell_paragraph_spans(cell)` → `list[tuple[int, int]]` — Return direct paragraph byte spans inside one table-cell XML chunk.

- `hwpx.table_patch.direct_table_cells(table)` → `list[TableCell]` — Return direct table cells with byte spans and logical addresses.

- `hwpx.table_patch.fill_cells(source, cells, *, output_path=..., fit_max_lines=..., min_font_pt=..., partial=...)` → `CellFillResult` — Byte-preserving fill of table cells by `(table_index, row, col)` address.

- `hwpx.table_patch.iter_table_spans(section)` → `list[tuple[int, int]]` — Return balanced table byte spans in document order.

- `hwpx.table_patch.read_source_bytes(source)` → `bytes` — Read a path or byte payload through the byte-preserving patch reader.

- `hwpx.table_patch.resolve_cell_target(source, locator)` → `ResolvedCellTarget` — Resolve one existing table/cell locator without mutating the package.

- `hwpx.table_patch.section_parts(data)` → `dict[str, bytes]` — Return HWPX section XML parts keyed by package member name.

- `hwpx.table_patch.strip_trailing_table_captions(source, *, output_path=...)` → `CellFillResult` — Strip short `(N) <word>` captions baked as trailing text of a table's wrapper paragraph (between `</hp:tbl>` and its `<hp:linesegarray>`).

- `hwpx.table_patch.table_summary(source)` → `list[dict[str, Any]]` — Compact per-table map (FR-006) — bounded output for a whole form in one read.

- `hwpx.table_patch.table_text(chunk)` → `str` — Return normalized text from one table/XML byte chunk.

- `hwpx.table_patch.verify_fill(before, after, *, oracle=..., require=..., edit_mask=..., work_dir=...)` — Render *before*/*after* in **real Hancom** and judge the fill.

### 모듈 `hwpx.templates`

- `hwpx.templates.blank_document_bytes()` → `bytes` — Return the binary payload for a minimal blank HWPX document.

### 모듈 `hwpx.tools.id_integrity`

### `hwpx.tools.id_integrity.IdIntegrityReport`

Result of checking known HWPX header-table ID references.

필드: `dangling`, `ignored`, `orphan_bin_data`

- `IdIntegrityReport.ok` (읽기) → `bool` — Whether no reference dangles.

- `hwpx.tools.id_integrity.check_id_integrity(document)` → `IdIntegrityReport` — Return dangling known header-table ID references for *document*.

### 모듈 `hwpx.tools.idempotence`

### `hwpx.tools.idempotence.IdempotenceReport`

Result of a two-round serialization fixed-point check.

필드: `ok`, `changed_parts`, `added_parts`, `removed_parts`

- `IdempotenceReport.summary()` → `str` — One line saying whether saving again gave the same parts, and which parts changed, were added or were removed when it did not.
- `IdempotenceReport.to_dict()` → `dict[str, object]` — This value as a plain `dict`, for JSON output.

- `hwpx.tools.idempotence.check_idempotent_pair(first, second)` → `IdempotenceReport` — Compare two serialized HWPX byte blobs at the part-content level.

### 모듈 `hwpx.tools.package_reconcile`

### `hwpx.tools.package_reconcile.PackageReconcileReport`

PackageReconcileReport(ok: 'bool', expected_sections: 'int', produced_sections: 'int', problems: 'tuple[str, ...]' = ())

필드: `ok`, `expected_sections`, `produced_sections`, `problems`

- `PackageReconcileReport.summary()` → `str` — One line: the number of section parts that match the model, or the problems found.
- `PackageReconcileReport.to_dict()` → `dict[str, object]` — This value as a plain `dict`, for JSON output.

- `hwpx.tools.package_reconcile.reconcile_package_with_document(produced_bytes, document)` → `PackageReconcileReport` — Assert the produced package's section-part count equals the model's.

### 모듈 `hwpx.tools.package_validator`

- `hwpx.tools.package_validator.EditorOpenSafetyReport` — `hwpx.EditorOpenSafetyReport` 와 같은 객체.

- `hwpx.tools.package_validator.PackageValidationReport` — `hwpx.PackageValidationReport` 와 같은 객체.

- `hwpx.tools.package_validator.is_editor_open_blocking_issue(issue)` → `bool` — Return whether a package issue should block editor-open-safe saves.

- `hwpx.tools.package_validator.validate_editor_open_safety` — `hwpx.validate_editor_open_safety` 와 같은 객체.

- `hwpx.tools.package_validator.validate_package` — `hwpx.validate_package` 와 같은 객체.

### 모듈 `hwpx.tools.page_guard`

### `hwpx.tools.page_guard.DocumentMetrics`

DocumentMetrics(section_count: 'int', paragraph_count: 'int', page_break_count: 'int', column_break_count: 'int', table_count: 'int', shape_count: 'int', control_count: '…

필드: `section_count`, `paragraph_count`, `page_break_count`, `column_break_count`, `table_count`, `shape_count`, `control_count`, `table_shapes`, `shape_types`, `control_types`, `text_char_total`, `text_char_total_nospace`, `paragraph_text_lengths`

- `hwpx.tools.page_guard.collect_metrics(source)` → `DocumentMetrics` — Count what a document holds (sections, paragraphs, tables and their shapes, text length and the like) as a `DocumentMetrics`, for `compare_metrics`.

- `hwpx.tools.page_guard.compare_metrics(reference, output, *, max_text_delta_ratio=..., max_paragraph_delta_ratio=...)` → `list[str]` — Compare the metrics of an output with those of its reference and return the differences as messages (empty when none): a different number of sections or tables, or text a…

- `hwpx.tools.page_guard.main(argv=...)` → `int` — The `hwpx-page-guard` command: compare an output file with a reference (`--reference`, `--output`) and exit non-zero when they differ.

### 모듈 `hwpx.tools.read_fidelity`

- `hwpx.tools.read_fidelity.collect_notes(doc)` → `list[NoteSpan]` — Return every footnote / endnote with body text and body formatting.

- `hwpx.tools.read_fidelity.fontface_maps(doc)` → `dict[str, dict[str, str]]` — Public: `{lang: {font_id: face_name}}` for surface reuse (MCP).

- `hwpx.tools.read_fidelity.run_span(text, style, fontfaces=...)` → `RunSpan` — Public: resolve one run's `RunSpan` (fontfaces from `fontface_maps`).

### 모듈 `hwpx.tools.redline`

- `hwpx.tools.redline.REDLINE_VERIFY_REPORT_VERSION` (상수, `str`)

- `hwpx.tools.redline.verify_redline(before_hwpx, after_hwpx, *, oracle=...)` → `dict[str, Any]` — Verify authored redline structure and fold in the VisualComplete report.

### 모듈 `hwpx.tools.repair`

- `hwpx.tools.repair.repair_from_recovered(source, output_path, *, overwrite=..., max_entry_size=..., max_total_size=..., max_source_size=...)` → `RepairResult` — Write a copy of a damaged HWPX at *output_path* from the members recovered by scanning the file's local ZIP records, for an archive whose directory cannot be read;

- `hwpx.tools.repair.repair_repack(source, output_path, *, overwrite=..., max_entry_size=..., max_total_size=...)` → `RepairResult` — Write a copy of a damaged HWPX package at *output_path* by reading every member that can be read and packing them again; returns a `RepairResult`.

### 모듈 `hwpx.tools.template_analyzer`

### `hwpx.tools.template_analyzer.CellSummary`

CellSummary(row: 'int', col: 'int', row_span: 'int', col_span: 'int', width: 'int | None', height: 'int | None', margin: 'dict[str, int]', vert_align: 'str | None', char_…

필드: `row`, `col`, `row_span`, `col_span`, `width`, `height`, `margin`, `vert_align`, `char_pr_id_refs`, `runs`, `text`

### `hwpx.tools.template_analyzer.CharPropertySummary`

CharPropertySummary(id: 'str', attributes: 'dict[str, str]', flags: 'dict[str, bool]', font_ref: 'dict[str, dict[str, str | None]]', human_readable: 'str')

필드: `id`, `attributes`, `flags`, `font_ref`, `human_readable`

### `hwpx.tools.template_analyzer.ColumnWidthSummary`

ColumnWidthSummary(widths: 'tuple[int | None, ...]', complete: 'bool', source_cell_count: 'int', skipped_colspan_cell_count: 'int')

필드: `widths`, `complete`, `source_cell_count`, `skipped_colspan_cell_count`

### `hwpx.tools.template_analyzer.FontFaceSummary`

FontFaceSummary(lang: 'str', fonts: 'tuple[dict[str, str], ...]')

필드: `lang`, `fonts`

### `hwpx.tools.template_analyzer.HeaderSummary`

HeaderSummary(font_count: 'int', char_pr_count: 'int', para_pr_count: 'int', border_fill_count: 'int')

필드: `font_count`, `char_pr_count`, `para_pr_count`, `border_fill_count`

### `hwpx.tools.template_analyzer.RunStyleReference`

RunStyleReference(section_path: 'str', run_index: 'int', char_pr_id_ref: 'str | None', text: 'str', style: 'dict[str, Any] | None')

필드: `section_path`, `run_index`, `char_pr_id_ref`, `text`, `style`

### `hwpx.tools.template_analyzer.SectionLayoutSummary`

SectionLayoutSummary(section_path: 'str', page_width: 'int | None', page_height: 'int | None', margins: 'dict[str, int]', computed_body_width: 'int | None')

필드: `section_path`, `page_width`, `page_height`, `margins`, `computed_body_width`

- `hwpx.tools.template_analyzer.TEMPLATE_ANALYSIS_SCHEMA_VERSION` (상수, `str`)

### `hwpx.tools.template_analyzer.TableSummary`

TableSummary(section_path: 'str', table_index: 'int', row_count: 'int', column_count: 'int', column_widths: 'ColumnWidthSummary', cells: 'tuple[CellSummary, ...]')

필드: `section_path`, `table_index`, `row_count`, `column_count`, `column_widths`, `cells`

### `hwpx.tools.template_analyzer.TemplateAnalysis`

TemplateAnalysis(schema_version: 'str', source_name: 'str', part_names: 'tuple[str, ...]', rootfiles: 'tuple[str, ...]', manifest_path: 'str', manifest_item_paths: 'tuple…

필드: `schema_version`, `source_name`, `part_names`, `rootfiles`, `manifest_path`, `manifest_item_paths`, `header_paths`, `section_paths`, `master_page_paths`, `history_paths`, `bin_data_paths`, `version_path`, `header_summary`, `font_faces`, `char_properties`, `section_layouts`, `table_summaries`, `run_style_references`, `proxy_metrics`

- `hwpx.tools.template_analyzer.analyze_template(source)` → `TemplateAnalysis` — Read an HWPX file as a template and return a `TemplateAnalysis` of its parts, relationships and styles.

- `hwpx.tools.template_analyzer.extract_template_parts(source, *, extract_dir=..., extract_header=..., extract_section=..., extract_section_dir=...)` → `tuple[Path, ...]` — Write parts of an HWPX file out as files (the whole package to *extract_dir*, the header to *extract_header*, sections to *extract_section* or *extract_section_dir*) and…

- `hwpx.tools.template_analyzer.main(argv=...)` → `int` — The `hwpx-analyze-template` command.

### 모듈 `hwpx.tools.text_extractor`

### `hwpx.tools.text_extractor.AnnotationOptions`

Configuration describing how inline annotations should be rendered.

필드: `highlight`, `highlight_start`, `highlight_end`, `highlight_summary`, `footnote`, `endnote`, `note_inline_format`, `note_placeholder`, `note_summary`, `note_joiner`, `hyperlink`, `hyperlink_target_format`, `hyperlink_placeholder`, `hyperlink_summary`, `control`, `control_placeholder`, `control_summary`, `control_joiner`

- `hwpx.tools.text_extractor.TextExtractor` — `hwpx.TextExtractor` 와 같은 객체.

### 모듈 `hwpx.tools.toc_author`

- `hwpx.tools.toc_author.add_native_toc(doc, *, at_index=..., title=..., level=..., leader=..., hyperlink=..., dirty=..., headings=..., section=..., lists=..., styles=...)` → `dict[str, Any]` — Insert a Hancom-native TABLEOFCONTENTS field region at `at_index` of section *section*.

- `hwpx.tools.toc_author.add_page_crossref(doc, paragraph, target_paragraph, *, cached_page=...)` → `dict[str, Any]` — Append a Hancom-native page CROSSREF (상호참조 → 쪽 번호) to `paragraph`.

- `hwpx.tools.toc_author.ensure_body_styles_not_collected(doc)` → `int` — Route non-empty 바탕글(style 0) paragraphs onto the 본문/Body style.

### 모듈 `hwpx.tools.toc_fidelity`

- `hwpx.tools.toc_fidelity.structural_report(source)` → `dict[str, Any]` — Oracle-free checks: fields present, anchors resolve, internal consistency.

- `hwpx.tools.toc_fidelity.toc_verify(source, *, oracle=..., pdf_path=..., extract=...)` → `dict[str, Any]` — Full verdict: structural report + (when a render is available) cached page numbers checked against rendered heading pages.

### 모듈 `hwpx.tools.validator`

- `hwpx.tools.validator.ValidationReport` — `hwpx.objects.ValidationReport` 와 같은 객체.

- `hwpx.tools.validator.validate_document(source, *, schema_dir=..., header_schema=..., section_schema=..., full_schema=...)` → `ValidationReport` — Validate the header and section XML parts of an HWPX archive.

### 모듈 `hwpx.document`

- `hwpx.document.HwpxDocument` — `hwpx.HwpxDocument` 와 같은 객체.

### 모듈 `hwpx.form_fit.engine`

- `hwpx.form_fit.engine.FitEngine` — `hwpx.form_fit.FitEngine` 와 같은 객체.

### 모듈 `hwpx.opc.package`

- `hwpx.opc.package.HwpxPackage` — `hwpx.HwpxPackage` 와 같은 객체.

### 모듈 `hwpx.oxml`

- `hwpx.oxml.HwpxOxmlParagraph` — `hwpx.model.Paragraph` 와 같은 객체.

- `hwpx.oxml.HwpxOxmlShape` — `hwpx.model.Shape` 와 같은 객체.

- `hwpx.oxml.HwpxOxmlTableCell` — `hwpx.model.TableCell` 와 같은 객체.

- `hwpx.oxml.Style` — `hwpx.objects.Style` 와 같은 객체.

### 모듈 `hwpx.oxml.memo`

- `hwpx.oxml.memo.HwpxOxmlMemo` — `hwpx.model.Memo` 와 같은 객체.

### 모듈 `hwpx.oxml.paragraph`

- `hwpx.oxml.paragraph.HwpxOxmlParagraph` — `hwpx.model.Paragraph` 와 같은 객체.

### 모듈 `hwpx.oxml.table`

- `hwpx.oxml.table.HwpxOxmlTable` — `hwpx.model.Table` 와 같은 객체.

### 모듈 `hwpx.quality`

- `hwpx.quality.QualityPolicy` — `hwpx.QualityPolicy` 와 같은 객체.

- `hwpx.quality.SavePipeline` — `hwpx.SavePipeline` 와 같은 객체.

- `hwpx.quality.VisualCompleteReport` — `hwpx.VisualCompleteReport` 와 같은 객체.

### 모듈 `hwpx.tools.doc_diff`

- `hwpx.tools.doc_diff.doc_diff` — `hwpx.doc_diff` 와 같은 객체.

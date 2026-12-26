# SPDX-License-Identifier: Apache-2.0
"""`doc.media` — BinData 이진 항목과 그림 참조 관리.

능력 레지스트리의 `picture` 영역은 두 쪽으로 갈린다. **그림 개체를 문단에
놓는 것**(`doc.add_picture`)은 python-docx 대응이라 루트에 남았고, **패키지가
품은 이진 항목을 관리하는 것**이 여기다 — 등록·목록·제거·치환·역참조.

둘이 다른 축인 이유: 하나는 본문 흐름의 개체이고, 하나는 OPC 패키지의 자산이다.
같은 그림을 두 문단이 참조할 수 있고, 개체를 지워도 항목은 남는다.
"""

from __future__ import annotations

from ...model import Picture
from ...objects import BinaryItem, PictureReplacement
from ._base import _Namespace

__all__ = ["MediaNamespace"]


class MediaNamespace(_Namespace):
    """BinData 이진 항목과 그림 참조 관리."""

    __slots__ = ()
    _path = "doc.media"

    def add_image(
        self, image_data: bytes, image_format: str, *, item_id: str | None = None
    ) -> "BinaryItem":
        """이미지를 패키지에 넣고 그 이진 항목을 돌려준다.

        5.x 는 매니페스트 id 문자열을 돌려줬다. ``str(item)`` 이 여전히 그
        id 라 f-string·경로 조립은 그대로 동작한다(이주 완충).

        *image_format* 은 ``png``·``jpg``(``jpeg``)·``gif``·``bmp``·``tif``(``tiff``)·
        ``svg``·``wmf``·``emf`` 중 하나이고, *image_data* 의 첫 바이트가 그 형식이어야
        한다. 아니면 아무것도 넣지 않고 ``HwpxValueError``(``media-image-invalid``)를
        낸다. 한/글은 그림이 아닌 데이터를 빈 틀로 보여 준다. ``error.context["detected"]``가
        첫 바이트로 본 실제 형식이다(그림이 아니면 ``None``).

        등록만 하고 본문에는 놓지 않는다. 돌려받은 항목을 문단에 준다. 표의 칸이면
        ``table.cell(row, col).paragraphs[0].add_picture(item, width=8504, height=5669)``.
        """

        from .. import media as _media

        _media.check_image(image_data, image_format)
        return _media.add_image(
            self._doc,
            image_data=image_data,
            image_format=image_format,
            item_id=item_id,
        )

    @property
    def images(self) -> "tuple[BinaryItem, ...]":
        """패키지가 품은 이진 이미지 항목 목록.

        header의 ``binDataList``에 있는 항목이 먼저 오고, ``content.hpf``
        매니페스트에만 있는 이진 항목(href가 ``BinData/`` 아래이거나
        media-type이 ``image/*``)이 매니페스트 순서로 뒤따른다. 한컴이
        저장한 파일은 보통 ``binDataList``가 없어 뒤쪽만 나온다.
        ``isEmbeded="0"``이고 href가 ``BinData/`` 밖이라 바깥 파일을 잇는
        항목은 넣지 않는다. 한/글은 OLE에도 ``isEmbeded="0"``을 쓰지만 그
        파일은 ``BinData/``에 두므로 OLE 항목은 넣는다. 파트가 없는 내장
        항목은 ``size=0``으로 나온다."""

        from .. import media as _media

        return _media.list_images(self._doc)

    def remove_image(self, item_id: "str | BinaryItem", *, force: bool = False) -> bool:
        """이진 항목을 제거한다. 없으면 ``False``.

        매니페스트 id(``"image1"``), 파트 경로(``"BinData/image1.png"``),
        ``images``가 돌려준 ``BinaryItem`` 가운데 무엇이든 받는다.
        매니페스트 항목·파트·header의 ``binItem``(있으면)을 함께 지운다.
        구역·header처럼 이진 항목이 아닌 매니페스트 항목은 지우지 않고
        ``False``를 돌려준다.

        문서가 아직 그 항목을 가리키면(그림, header의 채우기 그림·그림
        글머리표, 바탕쪽, 동영상 파일·포스터, OLE, 내장 글꼴) 아무것도
        바꾸지 않고 ``HwpxValueError``(``media-item-in-use``)를 낸다.
        ``context["references"]``가 가리키는 곳이다. ``force=True``면
        그래도 지우고 그 참조는 끊긴 채 남는다."""

        from .. import media as _media

        return _media.remove_image(self._doc, item_id=item_id, force=force)

    def remove_unused_images(self) -> "tuple[BinaryItem, ...]":
        """문서가 어디서도 가리키지 않는 이진 항목을 모두 지우고, 지운 항목을 돌려준다.

        한/글은 문서를 저장할 때 쓰지 않는 이진 항목을 지운다. 개체의 ``remove()``는 그 개체가
        보이던 이진 항목만 바로 정리하고, 다른 길로 그림을 지우면(``section.clear_body()``, 문단 삭제,
        ``remove(remove_orphaned=False)``) 그 이진 항목은 패키지에 남는다. 이것은 그런 항목을 한꺼번에 지운다.
        :meth:`remove_image`가 확인하는 참조(그림, 채우기 그림·그림 글머리표, 바탕쪽,
        동영상, OLE, 내장 글꼴)가 하나라도 있으면 지우지 않는다."""

        from .. import media as _media

        return _media.remove_unused_images(self._doc)

    @property
    def pictures(self) -> "tuple[Picture, ...]":
        """문서 본문의 그림 개체 전부를 문서 순서로 돌려준다.

        표 칸·글상자·각주·묶음 안의 그림도 든다. 하나하나가 ``model.Picture``라 이진 항목
        (``item_id``)·크기(``width``·``height``, ``resize``)·자르기(``crop``)·설명·위치를 읽고 고치고
        ``remove()``로 지운다. ``remove()``는 다른 곳에서 쓰지 않게 된 그 그림의 이진 항목도 함께
        지운다(``remove(remove_orphaned=False)``면 남긴다). 남은 것은 :meth:`remove_unused_images`가 지운다.
        :meth:`replace_picture` 의 ``index`` 가 이 순서다.
        """

        from .. import media as _media

        return _media.pictures(self._doc)

    def replace_picture(
        self,
        image_data: bytes,
        image_format: str,
        *,
        index: int = 0,
        old_item_id: str | None = None,
        remove_orphaned: bool = True,
        item_id: str | None = None,
    ) -> "PictureReplacement":
        """그림 개체가 가리키는 이진 항목을 새 이미지로 바꾼다.

        바꿀 그림은 :attr:`pictures` 의 *index* 번째(0부터)다. *old_item_id* 를 주면 그 이진 항목을
        보이는 그림들 가운데 *index* 번째다. 새 이미지의 항목 id 는 *item_id* (주지 않으면 새로 매긴다),
        *remove_orphaned* 면 더 쓰이지 않는 옛 항목을 지운다.
        """

        from .. import media as _media

        return _media.replace_picture(
            self._doc,
            image_data=image_data,
            image_format=image_format,
            index=index,
            old_item_id=old_item_id,
            remove_orphaned=remove_orphaned,
            item_id=item_id,
        )

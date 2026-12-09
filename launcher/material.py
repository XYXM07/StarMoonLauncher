"""Native glass optics over the window's cached wallpaper."""
import math

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import QApplication, QGraphicsBlurEffect, QGraphicsPixmapItem, QGraphicsScene
from .themes import palette, color, blend


def blur_backdrop(pixmap, radius=24):
    # Render once per background/size change, never once per hover or page frame.
    pad = radius * 2
    extended = QPixmap(pixmap.width() + pad * 2, pixmap.height() + pad * 2)
    extended.fill(Qt.transparent)
    painter = QPainter(extended)
    painter.drawPixmap(extended.rect(), pixmap)
    painter.drawPixmap(pad, pad, pixmap)
    painter.end()
    scene = QGraphicsScene()
    item = QGraphicsPixmapItem(extended)
    scene.addItem(item)
    effect = QGraphicsBlurEffect()
    effect.setBlurRadius(radius)
    effect.setBlurHints(QGraphicsBlurEffect.QualityHint)
    item.setGraphicsEffect(effect)
    result = QImage(pixmap.size(), QImage.Format_ARGB32_Premultiplied)
    result.fill(Qt.transparent)
    painter = QPainter(result)
    scene.render(painter, QRectF(result.rect()), QRectF(pad, pad, pixmap.width(), pixmap.height()))
    painter.end()
    return QPixmap.fromImage(result)


def feather_reflection(painter, bounds, radius, depth):
    # Build the same falloff on all four sides and around each rounded corner.
    # The linear and radial gradients meet at the corner centers.
    def gradient_stops(gradient, start):
        for t, alpha in ((0, 0), (.25, 40), (.5, 128), (.75, 215), (1, 255)):
            gradient.setColorAt(start + (1-start)*t, QColor(0, 0, 0, alpha))

    left, top, right, bottom = bounds.getCoords()
    x1, x2 = left + radius, right - radius
    y1, y2 = top + radius, bottom - radius
    for area, inner, outer in (
        (QRectF(x1, top, x2-x1, depth), QPointF(0, top+depth), QPointF(0, top)),
        (QRectF(x1, bottom-depth, x2-x1, depth), QPointF(0, bottom-depth), QPointF(0, bottom)),
        (QRectF(left, y1, depth, y2-y1), QPointF(left+depth, 0), QPointF(left, 0)),
        (QRectF(right-depth, y1, depth, y2-y1), QPointF(right-depth, 0), QPointF(right, 0)),
    ):
        if not area.isEmpty():
            gradient = QLinearGradient(inner, outer)
            gradient_stops(gradient, 0)
            painter.fillRect(area, gradient)
    for x, corner_x in ((x1, left), (x2, x2)):
        for y, corner_y in ((y1, top), (y2, y2)):
            gradient = QRadialGradient(QPointF(x, y), radius)
            gradient_stops(gradient, 1 - depth/radius)
            painter.fillRect(QRectF(corner_x, corner_y, radius, radius), gradient)


def draw_reflection(widget, painter, bounds, source, sharp, radius, depth, refraction, origin, frost):
    # Limit the offscreen surface to the part over the cached backdrop. This
    # also bounds allocations for cards taller than the scroll viewport.
    visible = bounds.toAlignedRect().intersected(sharp.rect().translated(-origin))
    if visible.isEmpty():
        return
    scale = min(2.0, widget.devicePixelRatioF())
    width, height = math.ceil(visible.width()*scale), math.ceil(visible.height()*scale)
    layer = QImage(width, height, QImage.Format_ARGB32_Premultiplied)
    if layer.isNull():
        return
    layer.fill(Qt.transparent)
    mask = QPainter(layer)
    mask.scale(width/visible.width(), height/visible.height())
    mask.translate(-visible.x(), -visible.y())
    feather_reflection(mask, bounds, radius, depth)
    mask.setCompositionMode(QPainter.CompositionMode_SourceIn)
    mask.setRenderHint(QPainter.SmoothPixmapTransform)
    dx = min(bounds.width()*.15, refraction*depth*1.4)
    dy = min(bounds.height()*.25, refraction*depth)
    mask.drawPixmap(bounds, sharp, source.adjusted(dx, dy, -dx, -dy))
    mask.end()
    painter.save()
    painter.setOpacity(painter.opacity() * (.69 if frost else .86))
    painter.drawImage(QRectF(visible), layer)
    painter.restore()


def draw_backdrop(widget, painter, bounds, radius, frost, refraction, amount):
    surface = widget
    while surface is not None and not hasattr(surface, "backdrop"):
        surface = surface.parentWidget()
    if surface is None:
        return
    sharp = surface.backdrop()
    if sharp.isNull():
        return

    origin = surface.mapFromGlobal(widget.mapToGlobal(QPoint())) if widget.isWindow() else widget.mapTo(surface, QPoint())
    source = bounds.translated(origin)
    painter.save()
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    painter.setOpacity(painter.opacity() * (.78 if frost else .88) * amount)
    painter.drawPixmap(bounds, surface.backdrop(blurred=frost), source)
    depth = min(radius * .70, 15)
    if refraction > 0 and depth >= 1:
        draw_reflection(widget, painter, bounds, source, sharp, radius, depth, refraction, origin, frost)
    painter.restore()


def paint_glass(widget, painter, bounds=None, radius=22, active=False, hover=0.0,
                shadow=True, sample=True, strength=None, danger=False, light_pos=None,
                frost=True, filled=False):
    """Paint a single rim around either a clear lens or a frosted surface."""
    painter.setRenderHint(QPainter.Antialiasing)
    app = QApplication.instance()
    bounds = QRectF(bounds if bounds is not None else widget.rect())
    if shadow:
        bounds.adjust(4, 3, -4, -7)
    else:
        bounds.adjust(1, 1, -1, -1)
    if bounds.isEmpty():
        return
    radius = min(radius, bounds.height() / 2, bounds.width() / 2)
    theme = palette()
    dark = theme["dark"]
    setting = app.property("glassOpacity")
    opacity = (setting if setting is not None else 72) / 100
    strength = max(0, min(1.2, opacity if strength is None else strength))
    if shadow:
        painter.setPen(Qt.NoPen)
        for spread, alpha in ((5, 9), (3, 13), (1, 18)):
            painter.setBrush(color("shadow", alpha + (6 if dark else 0)))
            painter.drawRoundedRect(bounds.adjusted(-spread*.65, 2-spread*.35, spread*.65, 3+spread*.4),
                                    radius+spread, radius+spread)
    path = QPainterPath()
    path.addRoundedRect(bounds, radius, radius)
    painter.save()
    painter.setClipPath(path)
    if sample:
        draw_backdrop(widget, painter, bounds, radius, frost,
                      (app.property("glassRefraction") or 0) / 100, min(1.0, sample))
    face = QLinearGradient(bounds.topLeft(), bounds.bottomLeft())
    if filled:
        tint = "danger" if danger else "action"
        top = blend(color(tint), Qt.white, .13 + hover*.09)
        bottom = color(tint)
        top.setAlpha(247)
        bottom.setAlpha(242)
        face.setColorAt(0, top)
        face.setColorAt(1, bottom)
    else:
        alpha = min(243, round((98 if frost else 29) + strength*(115 if frost else 145)))
        top = color("surface", min(250, alpha + (12 if dark else 28)))
        bottom = color("surface", max(0, alpha - 12))
        face.setColorAt(0, top)
        face.setColorAt(.55, color("surface", alpha))
        face.setColorAt(1, bottom)
    painter.fillPath(path, face)
    if active and not filled:
        painter.fillPath(path, color("accent", 19 if dark else 22))
    if danger and not filled:
        painter.fillPath(path, color("danger", 24))
    light = QRadialGradient(light_pos or QPointF(bounds.left()+bounds.width()*.28, bounds.top()),
                            max(20, min(bounds.width()*.55, bounds.height()*1.8)))
    light.setColorAt(0, QColor(255,255,255,round((16 if dark else 30)+hover*29)))
    light.setColorAt(1, QColor(255,255,255,0))
    painter.fillPath(path, light)
    painter.restore()

    rim = QLinearGradient(bounds.topLeft(), bounds.bottomRight())
    rim.setColorAt(0, QColor(255,255,255,119 if dark else 224))
    rim.setColorAt(.33, QColor(255,255,255,58 if dark else 118))
    rim.setColorAt(.62, color("shadow", 38 if dark else 32))
    rim.setColorAt(1, QColor(255,255,255,72 if dark else 162))
    painter.setBrush(Qt.NoBrush)
    painter.setPen(QPen(rim, .95))
    painter.drawPath(path)


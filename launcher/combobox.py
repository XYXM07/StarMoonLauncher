"""Rounded, searchable native dropdowns with keyboard and popup scrolling."""
from PySide6.QtCore import (QEasingCurve, QEvent, QPoint, QPointF, QRectF, QSize,
                            QSortFilterProxyModel, Qt, QVariantAnimation)
from PySide6.QtGui import QPainter, QPainterPath, QPen, QPolygonF, QRegion
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QFrame, QLineEdit,
                               QListView, QStyledItemDelegate, QStyle, QVBoxLayout, QLayout, QSizePolicy)
from .material import paint_glass
from .i18n import tr
from .themes import color


class MenuDelegate(QStyledItemDelegate):
    ROW_HEIGHT = 38

    def __init__(self, combo):
        super().__init__(combo.menu)
        self.combo = combo

    def sizeHint(self, option, index):
        return QSize(180, self.ROW_HEIGHT)

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        selected = self.combo.proxy.mapToSource(index).row() == self.combo.currentIndex()
        highlighted = bool(option.state & (QStyle.State_Selected | QStyle.State_MouseOver))
        enabled = bool(index.flags() & Qt.ItemIsEnabled)
        rect = QRectF(option.rect).adjusted(3,2,-3,-2)
        if selected or highlighted:
            painter.setPen(Qt.NoPen)
            painter.setBrush(color("accent", 37) if selected else color("text", 18))
            painter.drawRoundedRect(rect,12,12)
        font = option.font
        if selected:
            font.setWeight(font.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(color("text") if enabled else color("muted"))
        text = str(index.data(Qt.DisplayRole) or "")
        text = option.fontMetrics.elidedText(text,Qt.ElideRight,int(rect.width()-46))
        painter.drawText(rect.adjusted(12,0,-30,0),Qt.AlignVCenter|Qt.AlignLeft,text)
        if selected:
            painter.setPen(QPen(color("primary"), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            x,y = rect.right()-20,rect.center().y()
            painter.drawPolyline(QPolygonF([QPointF(x-4,y),QPointF(x-1,y+3),QPointF(x+5,y-4)]))
        painter.restore()


class ComboPopup(QFrame):
    RADIUS = 24

    def __init__(self, owner):
        super().__init__(owner,Qt.Popup|Qt.FramelessWindowHint|Qt.NoDropShadowWindowHint)
        self.owner = owner
        self.setAttribute(Qt.WA_TranslucentBackground)
        # Closing a Qt.Popup on its anchor must consume the outside click.
        # Otherwise Qt replays it to the combo and opens the menu again.
        self.setAttribute(Qt.WA_NoMouseReplay)
        self.setProperty("comboPopup",True)
        self.setObjectName("combo-popup")
        self.progress = 1.0
        self.opens_above = False
        self.anchor_center = 0.0

    def visible_glass(self):
        bounds = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        height = min(bounds.height(), self.owner.height() + (bounds.height()-self.owner.height()) * self.progress)
        width = min(bounds.width(), self.owner.width() + (bounds.width()-self.owner.width()) * self.progress)
        # Interpolate from the anchor toward the final popup center when the
        # screen edge forced the two controls out of alignment.
        center = self.anchor_center*(1-self.progress) + bounds.center().x()*self.progress
        x = min(max(bounds.left(), center-width/2), bounds.right()-width)
        y = bounds.bottom()-height if self.opens_above else bounds.top()
        return QRectF(x, y, width, height)

    def reveal(self, progress):
        self.progress = progress
        self.update_clip()
        self.update()
        self.owner.update()

    def update_clip(self):
        bounds = self.visible_glass()
        radius = min(self.RADIUS, bounds.height()/2)
        path = QPainterPath()
        path.addRoundedRect(bounds, radius, radius)
        self.setMask(QRegion(path.toFillPolygon().toPolygon()))

    def paintEvent(self,event):
        painter = QPainter(self)
        painter.setCompositionMode(QPainter.CompositionMode_Source)
        painter.fillRect(self.rect(),Qt.transparent)
        painter.setCompositionMode(QPainter.CompositionMode_SourceOver)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        bounds = self.visible_glass()
        radius = min(self.RADIUS, bounds.height()/2)
        painter.setBrush(color("surface", 211))
        painter.drawRoundedRect(bounds, radius, radius)
        paint_glass(self, painter, bounds.adjusted(-1, -1, 1, 1), radius=radius,
                    shadow=False, strength=.85, hover=(1-self.progress)*.8, sample=True)

    def resizeEvent(self,event):
        self.update_clip()
        super().resizeEvent(event)

    def hideEvent(self,event):
        self.owner.popup_animation.stop()
        self.owner.update()
        super().hideEvent(event)

    def mousePressEvent(self,event):
        if not self.mask().contains(event.position().toPoint()):
            self.setAttribute(Qt.WA_NoMouseReplay)
            self.owner.hidePopup()
            event.accept()
            return
        super().mousePressEvent(event)


class GlassComboBox(QComboBox):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(39)
        self.setMinimumWidth(0)
        self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.setSizePolicy(QSizePolicy.Preferred,QSizePolicy.Fixed)
        self.popup = ComboPopup(self)
        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setSourceModel(self.model())
        self.proxy.setFilterCaseSensitivity(Qt.CaseInsensitive)
        self.proxy.setFilterKeyColumn(0)
        self.search = QLineEdit(self.popup)
        self.search.setPlaceholderText(tr("搜索选项…"))
        self.search.textChanged.connect(self.proxy.setFilterFixedString)
        self.search.installEventFilter(self)
        self.menu = QListView(self.popup)
        self.menu.setModel(self.proxy)
        self.menu.setItemDelegate(MenuDelegate(self))
        self.menu.setFrameShape(QFrame.NoFrame)
        self.menu.setMouseTracking(True)
        self.menu.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.menu.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.menu.setTextElideMode(Qt.ElideRight)
        self.menu.setStyleSheet("QListView {background:transparent;border:none;outline:none;padding:0;} QListView::item {padding:0;}")
        self.menu.installEventFilter(self)
        self.menu.clicked.connect(self.choose)
        layout = QVBoxLayout(self.popup)
        layout.setSizeConstraint(QLayout.SetNoConstraint)
        layout.setContentsMargins(8,8,8,8)
        layout.setSpacing(6)
        layout.addWidget(self.search)
        layout.addWidget(self.menu)
        self.popup_animation = QVariantAnimation(self)
        self.popup_animation.setDuration(230)
        self.popup_animation.setEasingCurve(QEasingCurve.OutQuint)
        self.popup_animation.setStartValue(0.0)
        self.popup_animation.setEndValue(1.0)
        self.popup_animation.valueChanged.connect(self.popup.reveal)

    def view(self):
        return self.menu

    def sizeHint(self):
        return QSize(180,max(39,self.fontMetrics().height()+18))

    def minimumSizeHint(self):
        return QSize(90,39)

    def paintEvent(self,event):
        painter = QPainter(self)
        opened = self.popup.isVisible()
        painter.setOpacity(1 if self.isEnabled() else .45)
        pulse = (1-self.popup.progress) if opened else 0
        paint_glass(self, painter, shadow=False, sample=.42 if opened else .16, radius=23,
                    hover=pulse, active=opened or self.hasFocus(), strength=.64, frost=False)
        painter.setFont(self.font())
        painter.setPen(color("text"))
        painter.drawText(self.rect().adjusted(12,0,-35,0),Qt.AlignVCenter|Qt.AlignLeft,
                         self.fontMetrics().elidedText(self.currentText(),Qt.ElideRight,max(1,self.width()-48)))
        x,y = self.width()-20,self.height()/2
        painter.setPen(QPen(color("muted"), 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.drawPolyline(QPolygonF([QPointF(x-3,y-2), QPointF(x,y-5), QPointF(x+3,y-2)]))
        painter.drawPolyline(QPolygonF([QPointF(x-3,y+2), QPointF(x,y+5), QPointF(x+3,y+2)]))

    def showPopup(self):
        if not self.count() or not self.isEnabled(): return
        if self.popup.isVisible(): return
        self.ensurePolished()
        self.popup.ensurePolished()
        for row in range(self.count()):
            self.setItemData(row,self.itemText(row),Qt.ToolTipRole)
        self.search.clear()
        searchable = self.count()>10
        self.search.setVisible(searchable)
        self.proxy.setSourceModel(self.model())
        current = self.proxy.mapFromSource(self.model().index(self.currentIndex(),0))
        self.menu.setCurrentIndex(current)
        screen = self.screen().availableGeometry()
        width = min(max(self.width(),200,min(520,max(self.fontMetrics().horizontalAdvance(self.itemText(i))+56 for i in range(self.count())))),screen.width()-16)
        margins = self.popup.layout().contentsMargins()
        extra = self.search.sizeHint().height() + self.popup.layout().spacing() if searchable else 0
        height = min(8, self.count()) * MenuDelegate.ROW_HEIGHT + margins.top() + margins.bottom() + extra
        top_left = self.mapToGlobal(QPoint())
        below = screen.bottom() - top_left.y() - self.height() - 16
        above = top_left.y() - screen.top() - 16
        opens_above = height > below and above > below
        height = min(height, max(40, above if opens_above else below))
        origin = QPoint(top_left.x(), top_left.y()-height-8 if opens_above else top_left.y()+self.height()+8)
        origin.setX(max(screen.left()+8,min(origin.x(),screen.right()-width-8)))
        origin.setY(max(screen.top()+8,origin.y()))
        self.popup.opens_above = opens_above
        self.popup.anchor_center = top_left.x() + self.width()/2 - origin.x()
        self.popup.setFixedSize(width,height)
        self.popup.move(origin)
        self.popup.layout().activate()
        self.menu.doItemsLayout()
        self.menu.scrollTo(current,QAbstractItemView.PositionAtCenter)
        animated = QApplication.instance().property("animations") is not False
        self.popup_animation.stop()
        self.popup.reveal(0.0 if animated else 1.0)
        self.popup.show()
        if animated:
            self.popup_animation.start()
        (self.search if searchable else self.menu).setFocus()
        self.update()

    def mousePressEvent(self,event):
        if event.button() == Qt.LeftButton:
            self.setFocus(Qt.MouseFocusReason)
            self.hidePopup() if self.popup.isVisible() else self.showPopup()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self,event):
        if event.button() == Qt.LeftButton:
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def hidePopup(self):
        self.popup_animation.stop()
        self.popup.hide()
        super().hidePopup()
        self.update()

    def choose(self,index):
        source = self.proxy.mapToSource(index)
        if not source.isValid() or not source.flags() & Qt.ItemIsEnabled: return
        row = source.row()
        self.hidePopup()
        self.setCurrentIndex(row)
        self.activated.emit(row)
        self.textActivated.emit(self.itemText(row))

    def eventFilter(self,watched,event):
        if event.type() == QEvent.KeyPress:
            if event.key() == Qt.Key_Escape:
                self.hidePopup(); self.setFocus(); return True
            if event.key() in (Qt.Key_Return,Qt.Key_Enter):
                self.choose(self.menu.currentIndex()); return True
            if watched is self.search and event.key() == Qt.Key_Down:
                self.menu.setCurrentIndex(self.proxy.index(0,0)); self.menu.setFocus(); return True
        return super().eventFilter(watched,event)

    def keyPressEvent(self,event):
        if event.key() in (Qt.Key_Space,Qt.Key_Return,Qt.Key_Enter,Qt.Key_F4) or event.key() == Qt.Key_Down and event.modifiers() & Qt.AltModifier:
            self.hidePopup() if self.popup.isVisible() else self.showPopup()
            event.accept()
        else:
            super().keyPressEvent(event)

    def wheelEvent(self,event):
        event.ignore()

    def hideEvent(self,event):
        self.hidePopup()
        super().hideEvent(event)

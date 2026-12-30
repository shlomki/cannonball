"""The native About window for the macOS app."""

from pathlib import Path

import objc
from AppKit import (
    NSBackingStoreBuffered,
    NSButton,
    NSColor,
    NSFont,
    NSForegroundColorAttributeName,
    NSImage,
    NSImageOnly,
    NSImageScaleProportionallyUpOrDown,
    NSImageView,
    NSLayoutAttributeCenterX,
    NSStackView,
    NSTextField,
    NSUserInterfaceLayoutOrientationVertical,
    NSWindow,
    NSWindowStyleMaskClosable,
    NSWindowStyleMaskTitled,
    NSWorkspace,
)
from Foundation import NSURL, NSAttributedString, NSEdgeInsetsMake, NSMakeRect, NSMakeSize, NSObject

from . import __version__, consts, updates

# The window mirrors the owner's other menu bar app: its sizes, spacing and wording.
TITLE_SIZE = 17  # points; SwiftUI's .title2 on macOS
COFFEE_WIDTH = 171  # points
CHECK_LABEL = "Check for updates…"
WEBSITE_LABEL = f"{consts.APP_NAME} website"
COFFEE_LABEL = "Buy me a coffee"
COFFEE_URL = "https://www.buymeacoffee.com/thomer"
COFFEE_IMAGE = Path(__file__).with_name("buy-me-a-coffee.png")


class AboutPanel(NSObject):
    def initWithApplication_updater_(self, application, updater):
        """*updater* is updates.updater()'s controller, or None."""
        panel = objc.super(AboutPanel, self).init()
        panel.updater = updater

        title = NSTextField.labelWithString_(consts.APP_NAME)
        title.setFont_(NSFont.boldSystemFontOfSize_(TITLE_SIZE))
        version = NSTextField.labelWithString_(f"Version {__version__}")
        version.setTextColor_(NSColor.secondaryLabelColor())
        author = NSTextField.labelWithString_(consts.AUTHOR)
        author.setTextColor_(NSColor.secondaryLabelColor())

        icon = NSImageView.imageViewWithImage_(application.applicationIconImage())
        icon.setImageScaling_(NSImageScaleProportionallyUpOrDown)
        icon.widthAnchor().constraintEqualToConstant_(64).setActive_(True)
        icon.heightAnchor().constraintEqualToConstant_(64).setActive_(True)

        panel.check = NSButton.buttonWithTitle_target_action_(CHECK_LABEL, updater, updates.CHECK)
        website = NSButton.buttonWithTitle_target_action_(WEBSITE_LABEL, panel, "openProject:")
        website.setBordered_(False)  # drawn as a link
        website.setAttributedTitle_(NSAttributedString.alloc().initWithString_attributes_(
            WEBSITE_LABEL, {NSForegroundColorAttributeName: NSColor.linkColor()}))
        coffee = NSButton.buttonWithTitle_target_action_(COFFEE_LABEL, panel, "openCoffee:")
        artwork = NSImage.alloc().initWithContentsOfFile_(str(COFFEE_IMAGE))
        if artwork is not None:
            size = artwork.size()
            artwork.setSize_(NSMakeSize(COFFEE_WIDTH, COFFEE_WIDTH * size.height / size.width))
            coffee.setImage_(artwork)
            coffee.setImagePosition_(NSImageOnly)
            coffee.setBordered_(False)
        coffee.setAccessibilityLabel_(COFFEE_LABEL)

        content = NSStackView.stackViewWithViews_([icon, title, version, author, panel.check, website, coffee])
        content.setOrientation_(NSUserInterfaceLayoutOrientationVertical)
        content.setAlignment_(NSLayoutAttributeCenterX)
        content.setSpacing_(10)
        content.setEdgeInsets_(NSEdgeInsetsMake(28, 28, 28, 28))
        size = content.fittingSize()

        panel.window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, max(304, size.width), size.height),
            NSWindowStyleMaskTitled | NSWindowStyleMaskClosable,
            NSBackingStoreBuffered,
            False,
        )
        panel.window.setTitle_(f"About {consts.APP_NAME}")
        panel.window.setContentView_(content)
        panel.window.setReleasedWhenClosed_(False)
        panel.window.setAutorecalculatesKeyViewLoop_(True)
        panel.window.center()
        return panel

    @objc.python_method
    def show(self):
        self.check.setEnabled_(updates.can_check(self.updater))
        self.window.makeKeyAndOrderFront_(None)

    def openProject_(self, _sender):
        NSWorkspace.sharedWorkspace().openURL_(NSURL.URLWithString_(consts.HOMEPAGE))

    def openCoffee_(self, _sender):
        NSWorkspace.sharedWorkspace().openURL_(NSURL.URLWithString_(COFFEE_URL))

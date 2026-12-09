---
name: microbot-script-gui
description: Build or change the settings GUI of a Microbot Hub plugin - RuneLite @Config interfaces (@ConfigGroup, @ConfigSection, @ConfigItem, @Range, @Alpha, @Units) that render the client's native settings screen, plus in-client PluginPanel controls and OverlayPanel status HUDs. Use when adding, renaming or reorganising a script's options, when a setting does not reach the running script, or when a plugin needs a side panel or on-screen status.
tags: [osrs, runelite, microbot, java, plugin-gui]
category: development
version: 1.0.0
author: Benzymee
---

# Microbot script settings GUI

Microbot plugins are RuneLite plugins, so the settings screen is generated from a `@Config` interface - there is no form code to write. Write Swing only when the user explicitly wants a side panel or an on-screen HUD.

## Pick the surface first

| Surface | Use for | Base class |
| --- | --- | --- |
| Config screen (default) | Anything the user sets once or tweaks mid-run: locations, food, thresholds, toggles, colours, item lists | `interface ... extends net.runelite.client.config.Config` |
| Side panel | Multi-step setup, a Start/Stop button, or controls that need live preview (skill tabs, quantity tables) | `extends net.runelite.client.ui.PluginPanel` + `NavigationButton` |
| Overlay HUD | Runtime status while the script runs: state, runtime, XP/profit, target | `extends net.runelite.client.ui.overlay.OverlayPanel` |

Do not create a `JFrame`/`JDialog` for script settings, and do not keep a parallel JSON/properties settings file that duplicates what the config screen already stores.

## Repository facts

- Plugin package: `src/main/java/net/runelite/client/plugins/microbot/<pluginname>/`, holding `<Plugin>Plugin.java`, `<Plugin>Script.java`, `<Plugin>Config.java`, `<Plugin>Overlay.java`.
- Docs and assets: `src/main/resources/net/runelite/client/plugins/microbot/<pluginname>/docs/`.
- Build one plugin (JDK 11): `./gradlew build -PpluginList=<Plugin>Plugin`. Several: `-PpluginList=A,B`. A bare `./gradlew build` builds every plugin and is only for release checks. `./gradlew validateJdkVersion` when the JDK is in doubt.
- Adding settings is a behaviour change: bump `static final String version` in the plugin class.

## 1. Config interface

One interface per plugin, `default` methods only (the ConfigManager supplies the proxy, so no implementation class is needed).

```java
package net.runelite.client.plugins.microbot.myscript;

import net.runelite.client.config.Alpha;
import net.runelite.client.config.Config;
import net.runelite.client.config.ConfigGroup;
import net.runelite.client.config.ConfigInformation;
import net.runelite.client.config.ConfigItem;
import net.runelite.client.config.ConfigSection;
import net.runelite.client.config.Range;
import net.runelite.client.config.Units;
import net.runelite.client.plugins.microbot.myscript.enums.Rock;

import java.awt.Color;

@ConfigGroup(MyScriptConfig.GROUP)
@ConfigInformation("Start at the Varrock west bank with a pickaxe in the bank.<br />Requires 41 Mining.")
public interface MyScriptConfig extends Config {
    String GROUP = "myscript"; // persistent namespace - never rename after release

    @ConfigSection(name = "General", description = "Target, food and antiban", position = 0)
    String generalSection = "general";

    @ConfigSection(name = "Banking", description = "Restock and bank routing", position = 1, closedByDefault = true)
    String bankingSection = "banking";

    @ConfigItem(keyName = "rock", name = "Rock", description = "Ore to mine", section = generalSection, position = 0)
    default Rock rock() { return Rock.IRON; }

    @ConfigItem(keyName = "food", name = "Food", description = "Item name eaten below the threshold", section = generalSection, position = 1)
    default String food() { return "Shark"; }

    @ConfigItem(keyName = "eatAt", name = "Eat at HP %", description = "Eat when hitpoints fall below this percentage", section = generalSection, position = 2)
    @Range(min = 1, max = 99)
    default int eatAt() { return 55; }

    @ConfigItem(keyName = "loot", name = "Loot items", description = "Comma separated item names", section = generalSection, position = 3)
    default String loot() { return "Uncut ruby, Coal"; }

    @ConfigItem(keyName = "tileColour", name = "Tile colour", description = "Colour of the highlighted target tile", section = generalSection, position = 4)
    @Alpha
    default Color tileColour() { return new Color(0, 255, 0, 120); }

    @ConfigItem(keyName = "restock", name = "Restock", description = "Bank when the inventory is full", section = bankingSection, position = 0)
    default boolean restock() { return true; }

    @ConfigItem(keyName = "bankWait", name = "Bank wait", description = "Ticks to wait after opening the bank", section = bankingSection, position = 1)
    @Units(Units.TICKS)
    @Range(min = 0, max = 10)
    default int bankWait() { return 2; }

    @ConfigItem(keyName = "lastRun", name = "Last run", description = "Internal", hidden = true, position = 99)
    default String lastRun() { return ""; }
}
```

Rules that matter:

- `keyName` is the persisted key inside `GROUP`. Renaming it silently resets every existing user's value; rename only when the meaning really changed, and say so in the summary.
- `section` is the **field name** of the `@ConfigSection` constant, not its display name.
- Annotation values must be compile-time constants, which is why `GROUP` is a `String` constant and the sections are fields.
- Types RuneLite renders natively: `boolean` (checkbox), `int`/`double` (spinner-style field), `String`, `Color` (+ `@Alpha` for transparency), any `Enum` (dropdown), `java.time.Duration`. There is no item picker - use a `String` of names and resolve through `Rs2Item`/`ItemID`.
- Enums go in an `enums/` subpackage as plain Java enums (see `cannonballsmelter/enums/Furnace.java`); override `toString()` when the constant name is not the label you want (`SHILO_VILLAGE` -> `Shilo Village`).
- `@Range` takes int bounds; it clips the UI but does not validate values written elsewhere, so still guard in the script.
- One section holds roughly 3-8 items. Beyond that, split by workflow (General / Combat / Banking / Failsafes).
- `hidden = true` is for internal state the script persists (last task, history). Never ship a real setting hidden.
- `@ConfigInformation` is the instructions block at the top of the screen; use it for location and inventory requirements, not for a wall of text.

## 2. Wire the config into the plugin

```java
@PluginDescriptor(
        name = PluginConstants.DEFAULT_PREFIX + "My Script",
        description = "Mines ore and banks",
        authors = { "you" },
        version = MyScriptPlugin.version,
        minClientVersion = "1.9.9.1",
        tags = { "mining", "skilling" },
        enabledByDefault = PluginConstants.DEFAULT_ENABLED,
        isExternal = PluginConstants.IS_EXTERNAL)
public class MyScriptPlugin extends Plugin {
    static final String version = "1.0.0";

    @Inject private MyScriptConfig config;
    @Inject private MyScriptScript script;
    @Inject private MyScriptOverlay overlay;
    @Inject private OverlayManager overlayManager;

    @Provides
    MyScriptConfig provideConfig(ConfigManager configManager) {
        return configManager.getConfig(MyScriptConfig.class);
    }

    @Override
    protected void startUp() {
        overlayManager.add(overlay);
        script.run(config);
    }

    @Override
    protected void shutDown() {
        script.shutdown();
        overlayManager.remove(overlay);
    }
}
```

The `@Provides` method must be in the plugin class or the config cannot be injected into the script or panels. When an overlay or panel is injected, do not also `new` it.

## 3. Read settings live

`run(config)` hands the script the injected config; read it inside the scheduled task so edits apply without restart.

```java
public boolean run(MyScriptConfig config) {
    mainScheduledFuture = scheduledExecutorService.scheduleWithFixedDelay(() -> {
        try {
            if (!super.run()) return;                 // pause/stop and break handler
            if (!Microbot.isLoggedIn()) return;
            if (Rs2Player.getHealthPercentage() < config.eatAt()) {
                Rs2Inventory.interact(config.food(), "Eat");
            }
        } catch (Exception ex) {
            Microbot.log("MyScript loop error: " + ex.getMessage());
        }
    }, 0, 600, TimeUnit.MILLISECONDS);
    return true;
}
```

Never cache `config.eatAt()` in a field or capture it before the lambda: that is the usual reason "changing the setting does nothing until restart". If a value genuinely must be snapshotted for a run, say so in its description ("applies on next start").

## 4. Write settings from a panel or overlay

```java
configManager.setConfiguration(MyScriptConfig.GROUP, "food", "Monkfish");
configManager.setConfiguration(MyScriptConfig.GROUP, "restock", false);
```

Use the `GROUP` constant, never a literal group string, and keep `keyName` values in one place if a panel writes them. A write persists immediately and the running script picks it up on its next read.

## 5. Status HUD

```java
public class MyScriptOverlay extends OverlayPanel {
    private final MyScriptPlugin plugin;

    @Inject
    MyScriptOverlay(MyScriptPlugin plugin) {
        super(plugin);
        this.plugin = plugin;
        setPosition(OverlayPosition.TOP_LEFT);
        setNaughty();
    }

    @Override
    public Dimension render(Graphics2D graphics) {
        panelComponent.setPreferredSize(new Dimension(200, 0));
        panelComponent.getChildren().add(TitleComponent.builder()
                .text("My Script - v" + MyScriptPlugin.version)
                .color(Color.GREEN)
                .build());
        panelComponent.getChildren().add(LineComponent.builder().build());
        panelComponent.getChildren().add(LineComponent.builder()
                .left("State: " + MyScriptScript.BOT_STATUS)
                .leftColor(Color.WHITE)
                .build());
        return super.render(graphics);
    }
}
```

Match the house pattern: `setNaughty()`, a title with the version, then one `LineComponent` per fact. Keep the overlay dumb - read state from the script/plugin, do not run game logic in `render`.

## 6. Side panel

Only when the config screen is not enough (multi-step setup, Start/Stop, live tables). Follow `autobankstander` and `shootingstar`:

```java
public class MyScriptPanel extends PluginPanel {
    private final MyScriptPlugin plugin;
    private final ConfigManager configManager;

    @Inject
    MyScriptPanel(MyScriptPlugin plugin, ConfigManager configManager) {
        this.plugin = plugin;
        this.configManager = configManager;
        setLayout(new BoxLayout(this, BoxLayout.Y_AXIS));
        setBorder(new EmptyBorder(10, 10, 10, 10));
        JLabel title = new JLabel("My Script");
        title.setFont(FontManager.getRunescapeBoldFont());
        title.setForeground(ColorScheme.BRAND_ORANGE);
        add(title);
        // Start/Stop buttons call plugin.getScript().run(plugin.getConfig()) and script.shutdown();
        // expose those with Lombok @Getter on the plugin fields, as autobankstander does
    }
}
```

Register it in `startUp` with `NavigationButton.builder().tooltip(...).icon(...).panel(panel).build()` and `clientToolbar.addNavigation(navButton)`; remove it and null the panel in `shutDown`. Injected panels must be created through Guice; panels created with `new` must not be `@Inject`ed.

## Verify

1. `./gradlew build -PpluginList=MyScriptPlugin` - catches bad annotation values, missing imports (e.g. `net.runelite.client.config.Units`) and non-constant `section` references.
2. Launch the client (`./gradlew run --args='--debug'` or the jar) and open the plugin's configuration screen (the client's standard plugin settings screen, same as any RuneLite plugin): sections appear in `position` order, every control shows its default, `@Range` clips, enums list correctly, colour opens a picker.
3. Change one value while the script runs and confirm the script reacts without a restart (log one read).
4. Restart the client and confirm the values persisted; a vanished value usually means `keyName`/`GROUP` changed or the method is not `default`.
5. Missing control: check `section` matches an existing constant field name, `keyName` is unique in the group, and the interface extends `Config`.

## Do not

- Do not add a `JFrame` settings window, or a second settings store next to the config interface.
- Do not invent annotation attributes: this client's config API has `name`, `description`, `position`, `section`, `keyName`, `hidden`, `closedByDefault`, `@Range(min,max)`, `@Alpha`, `@Units`, `@ConfigInformation`. There is no `@DecimalMin`, no `@ConfigTitle`, no built-in item or NPC picker.
- Do not renumber `position` values only to insert one item; renumber the whole section instead so the intent stays readable.
- Do not add a setting the script never reads, and do not claim the GUI is verified from a successful compile alone.

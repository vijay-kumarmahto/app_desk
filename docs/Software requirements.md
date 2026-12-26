# Software Requirements

## 1. Summary of the Application

AppDesk is a universal Linux application manager designed to provide a centralized and user-friendly interface for managing installed applications across Linux distributions.

AppDesk shall be a graphical user interface (GUI) based Linux application, distributed in multiple package formats to enable installation across different Linux distributions and their supported package management systems.

The application automatically detects its operating environment and adapts to the available package managers, installation mechanisms and system capabilities.

AppDesk is divided into three main functional modules:

- **Explore:** Enables users to discover available software and install applications from different supported platforms, package managers and installation sources through a unified interface.
- **Installed:** Enables users to discover, inspect and manage software already installed on their system, regardless of its installation method or software category.
- **Updates:** Enables users to identify available software updates and update installed applications across supported package managers and installation sources through a unified interface.

AppDesk shall provide a unified, context-aware search functionality that operates according to the currently active functional module.

- **Explore:** Search for software available for installation across supported sources.
- **Installed:** Search for software already installed on the system.
- **Updates:** Search for installed software with available updates.

Search results shall be relevant to the active module instead of combining results from all three modules.

AppDesk shall provide a common header across its three main functional modules, containing the following navigation and application-wide controls:

- **Explore:** Access software discovery and installation.
- **Installed:** Access installed software management.
- **Updates:** Access software update management.
- **Search:** Provide context-aware search based on the active module.
- **Theme Toggle:** Allow users to switch between light and dark themes.
- **Settings:** Access application preferences and configurations.
- **Hamburger Menu:** Access additional application-level options.

The header shall remain accessible across all three modules.

AppDesk aims to simplify application management while ensuring security, reliability, extensibility and cross-distribution compatibility.

## 2. Functional Requirements

### 2.1 Explore

#### Feature 14 — Software Installation Source Selection

**Description:**

AppDesk shall allow users to explore and select the source from which they want to discover and install software.

**Requirements:**

1. Allow users to select from the following installation sources:
   - All Sources
   - APT
   - Snap
   - Flatpak
   - More Sources
2. Provide access to additional supported installation sources and formats, including:
   - DEB
   - RPM
   - Pacman
   - AppImage
   - Standalone applications
   - Web applications and PWAs
   - TAR.GZ, TAR.XZ and other supported archive formats.
3. Display available software from all supported sources when All Sources is selected.
4. Display software relevant to the selected source.
5. Apply active search criteria within the selected installation source.
6. Display different available installation sources for the same application, allowing users to choose their preferred source.
7. Identify unavailable or unsupported installation sources.
8. Distinguish software available through online repositories from software requiring user-provided installation files or URLs.

#### Feature 15 — Featured Application Banners

**Description:**

AppDesk shall provide featured application banners within the Explore module to highlight available software and showcase its latest features, similar in purpose to banners found in software stores such as Flathub and Snap Store.

**Requirements:**

1. Display featured application banners at the top of the Explore section.
2. Display the featured application's thumbnail, name and available promotional artwork in the first banner.
3. Showcase the application's latest features, improvements and release highlights in the subsequent banners.
4. Allow users to navigate between available banners.
5. Allow users to access the corresponding application's details by selecting a banner.
6. Display featured applications relevant to the selected installation source.
7. Use available application metadata and promotional content without displaying fabricated information.
8. Gracefully handle applications without available promotional artwork or release highlights.

#### Feature 16 — Application Recommendations and Discovery

**Description:**

AppDesk shall allow users to discover relevant and popular applications based on general software popularity and their recent search activity.

**Requirements:**

1. Display popular applications based on available installation or download statistics.
2. Display commonly used applications across different software categories.
3. Recommend applications relevant to the user's recent search history.
4. Display recommendations relevant to the selected installation source.
5. Update recommendations periodically based on available information.
6. Allow users to access the details of recommended applications.
7. Indicate whether a recommended application is already installed.
8. Display general recommendations when no search history is available.
9. Allow users to clear their search history.
10. Keep personal search history local and prevent unauthorized sharing of user activity.
11. Avoid presenting fabricated popularity rankings when reliable statistics are unavailable.

### 2.2 Installed

#### Feature 1 — Unified Installed Application Discovery

**Description:**

AppDesk shall provide a unified inventory of all discoverable software on a Linux system, regardless of its installation method, package format or software category.

**Requirements:**

1. Discover applications, system packages, libraries, dependencies, runtimes, services, drivers and development tools.
2. Discover software regardless of its installation method, including APT, DEB, RPM, Pacman, Snap, Flatpak, AppImage, standalone executables, web applications, PWAs, extracted archives and manually installed software.
3. Discover both current-user and system-wide installations.
4. Discover software with or without a graphical interface.
5. Classify discovered software by category and installation method.
6. Display each installation of the same application separately when installed through different installation methods, allowing users to choose which installation to retain.
7. Support automatic discovery and manual refresh.
8. Distinguish verified installations from unverified software candidates.
9. Notify users when discovery is incomplete or unsuccessful.

#### Feature 2 — Application Launching

**Description:**

AppDesk shall allow users to directly open supported installed applications from within its graphical user interface.

**Requirements:**

1. Allow users to open supported installed applications directly from AppDesk.
2. Support application launching regardless of the supported installation method.
3. Provide the Open action only for launchable applications.
4. Open the specific installation selected by the user when multiple installations of the same application exist.
5. Notify users when an application fails to launch.

#### Feature 3 — Application Cache Cleanup

**Description:**

AppDesk shall allow users to clear cached data associated with supported applications to recover storage space without affecting essential application data or configurations.

**Requirements:**

1. Identify cache data associated with installed applications.
2. Display the amount of recoverable cache storage, where measurable.
3. Allow users to clear the cache of individual supported applications.
4. Prevent deletion of application configurations, user data and unrelated files.
5. Display the amount of storage recovered after cleanup.
6. Notify users of successful, partially successful or failed cache cleanup.

#### Feature 4 — Application Reset

**Description:**

AppDesk shall allow users to reset supported applications to their initial local post-installation state without uninstalling them.

**Requirements:**

1. Allow users to reset individual supported applications without uninstalling them.
2. Remove application-specific local data, cache, preferences and configurations.
3. Require the application to be stopped before resetting its data, where necessary.
4. Inform users about the data that will be permanently removed.
5. Require explicit user confirmation before resetting an application.
6. Protect unrelated application data, shared configurations and system files.
7. Notify users of successful, partially successful or failed resets.
8. Restrict reset operations to locally stored application data. Cloud-stored data, online accounts, remote configurations and external services remain the responsibility of the respective application or service provider.

#### Feature 5 — Software Uninstallation

**Description:**

AppDesk shall allow users to safely uninstall supported applications, packages, libraries, dependencies and other software components that are not protected or required for essential system functionality.

**Requirements:**

1. Allow users to uninstall supported software regardless of its installation method.
2. Support individual uninstallation of applications, packages, libraries, dependencies, runtimes and other removable software components.
3. Identify and protect software components required for essential system functionality.
4. Identify software dependencies that may be affected by uninstallation.
5. Display potential consequences before uninstalling software.
6. Prevent uninstallation when it would compromise essential system functionality.
7. Uninstall only the specific software installation selected by the user.
8. Provide an optional choice to remove associated application data, cache and configurations.
9. Require explicit user confirmation before uninstallation.
10. Obtain necessary system authorization when required.
11. Notify users of successful, partially successful or failed uninstallation.
12. Refresh the installed software inventory after uninstallation.

#### Feature 6 — Application Details and Storage Information

**Description:**

AppDesk shall allow users to view detailed information about any discovered software component by selecting it from the installed software inventory.

**Requirements:**

1. Display available application metadata, including:
   - Application name and icon.
   - Package name or unique identifier.
   - Installed version.
   - Description.
   - Developer or publisher.
   - Category.
   - License.
   - Architecture.
   - Official website.
   - Installation method and source.
   - Installation date, where available.
2. Display available application-related locations, including:
   - Installation location.
   - Executable location.
   - Application data locations.
   - Cache locations.
   - Configuration locations.
3. Display storage consumption with a breakdown of:
   - Installed application size.
   - Application data size.
   - Cache size.
   - Configuration size.
   - Total attributable storage consumption.
4. Display available dependencies and their information.
5. Display whether the software is running, where applicable.
6. Display whether the software is protected by the system.
7. Display the applicable actions: Open, Clear Cache, Reset and Uninstall.
8. Display information specific to the selected installation when multiple installations exist.
9. Mark unavailable or unverified information appropriately instead of displaying inaccurate values.

10. Display available application permission information, including:
   - Filesystem access.
   - Network and internet access.
   - Camera and microphone access.
   - Location access.
   - Device access.
   - Administrative or elevated privileges.
   - Other available application-specific permissions.

AppDesk shall distinguish between granted, denied, requested and unknown permissions where this information is available. Unavailable permission information must be reported as unknown rather than assumed to be denied.

**Storage reporting:** Shared dependencies shall be identified separately to avoid double-counting storage consumption. Estimated storage values shall be clearly distinguished from verified measurements.

#### Feature 7 — Quick Actions Context Menu

**Description:**

AppDesk shall provide a context menu when users right-click any discovered software component, enabling quick access to applicable actions without opening its detailed information page.

**Requirements:**

1. Display a context menu when users right-click a software entry.
2. Display the selected application's name in the context menu.
3. Provide the following actions, where applicable:
   - Open
   - Clear Cache
   - Reset
   - Uninstall
   - Details
4. Display only actions supported by the selected software component.
5. Prevent destructive actions on protected software components or data.
6. Perform actions only on the selected software installation.
7. Maintain the existing confirmation, authorization and safety requirements for every action.

#### Feature 8 — Application Force Stop

**Description:**

AppDesk shall allow users to immediately terminate supported running applications and their exclusively associated background processes and services without affecting protected system components or unrelated applications.

**Requirements:**

1. Allow users to force stop supported running applications.
2. Immediately initiate forced termination of the selected application.
3. Terminate all verified processes and background services exclusively associated with the selected application.
4. Prevent termination of protected system applications, processes and services.
5. Protect shared services and processes required by other applications.
6. Terminate only the specific application installation selected by the user.
7. Obtain necessary system authorization when required.
8. Notify users of successful, partially successful or failed termination.
9. Refresh the application's running status after termination.
10. Warn users about potential loss of unsaved data before force stopping.

#### Feature 9 — Application Filtering and Sorting

**Description:**

AppDesk shall allow users to filter and sort discovered software according to their preferences.

**Requirements:**

1. Support filtering by installation source, including:
   - All Sources
   - APT, DEB, RPM, Snap, Flatpak, AppImage and other supported sources.
2. Support filtering by software type, including:
   - All Types
   - Applications, system packages, libraries, dependencies, runtimes, services, drivers and development tools.
3. Support filtering by installation scope:
   - All Scopes
   - User
   - System
4. Support sorting by:
   - Name — ascending and descending.
   - Storage size — smallest to largest and largest to smallest.
   - Installation source — ascending and descending.
5. Allow users to apply multiple filter categories simultaneously.
6. Allow users to combine filtering and sorting with active search criteria.
7. Provide a Clear Filters action that restores all filter categories to their default values.
8. Inform users when no software matches the selected filters.

#### Feature 10 — Context-Aware Application Refresh

**Description:**

AppDesk shall allow users to refresh installed software information based on the current search and filter criteria.

**Requirements:**

1. Allow users to manually refresh the installed software inventory.
2. Refresh the complete software inventory when no search or filter criteria are active.
3. Refresh software matching the active search criteria when a search is performed.
4. Refresh software matching the selected filters when filters are active.
5. Respect combined search and filter criteria during refresh.
6. Preserve active search, filtering and sorting preferences after refresh.
7. Reflect newly installed, updated or removed software within the refreshed scope.
8. Notify users when the refresh is unsuccessful or incomplete.

**Expected refresh behaviour:**

| Current criteria | Refresh scope |
|---|---|
| No search or filters | All installed software |
| Search: Java | All software matching Java |
| Source: Snap | All Snap software |
| Type: Library | All libraries |
| Search: Java, Source: APT | Java software installed through APT |

A targeted refresh shall also discover newly installed matching software rather than merely refreshing entries that are already displayed.

#### Feature 17 — Application Storage Analysis

**Description:**

AppDesk shall provide an overview of storage consumed by installed software and its associated files.

**Requirements:**

1. Display total storage attributable to discovered software.
2. Display storage consumption by individual application.
3. Classify storage consumption by:
   - Installed software.
   - Application data.
   - Cache.
   - Configurations.
   - Shared dependencies.
4. Display storage consumption grouped by installation source and software type.
5. Identify applications consuming the most storage.
6. Display potentially recoverable cache storage.
7. Prevent double-counting of shared files and dependencies.
8. Distinguish verified, estimated and unavailable storage information.
9. Allow users to access the details of identified software components.

#### Feature 18 — Duplicate Application Detection

**Description:**

AppDesk shall identify multiple installations of the same application, allowing users to review them and decide which installations to retain.

**Requirements:**

1. Detect applications installed through multiple installation methods.
2. Detect different installed versions of the same application.
3. Group related installations for comparison while preserving their individual identities.
4. Display available comparison information, including:
   - Application name.
   - Installed version.
   - Installation source.
   - Installation scope.
   - Storage consumption.
   - Running status.
5. Display the combined attributable storage consumption of duplicate installations.
6. Allow users to choose which installations to retain or uninstall.
7. Apply all existing software uninstallation and system protection requirements.
8. Distinguish confirmed duplicate installations from uncertain matches.
9. Never automatically uninstall duplicate applications.

### 2.3 Updates

#### Feature 11 — Update Filtering, Sorting and Selection

**Description:**

AppDesk shall allow users to filter, sort and select installed software with available updates.

**Requirements:**

1. Support filtering by installation source, including All Sources, APT, DEB, Snap, Flatpak and other supported sources.
2. Support filtering by software type, including All Types, applications, libraries, system packages, dependencies and other software components.
3. Support filtering by installation scope:
   - All Scopes
   - User
   - System
4. Support ascending and descending sorting by:
   - Name
   - Storage size
   - Installation source
5. Allow multiple filter categories to be applied simultaneously alongside active search criteria.
6. Provide a Clear Filters action to restore default filter values.
7. Allow users to individually select and deselect software for updating.
8. Provide a Select All toggle action:
   - Select all eligible software matching the current search and filters.
   - Deselect all eligible software within the current search and filter scope when toggled again.
9. Prevent selection of software that cannot be updated.
10. Inform users when no available updates match the selected criteria.

#### Feature 12 — Check for Updates

**Description:**

AppDesk shall allow users to manually check for available software updates across supported installation sources.

**Requirements:**

1. Allow users to initiate a check for available updates.
2. Discover available updates across supported installation sources.
3. Identify the currently installed version and available update version.
4. Display newly available updates and remove entries that are no longer eligible for updates.
5. Preserve active search, filtering and sorting criteria.
6. Notify users when no updates are available.
7. Notify users when update checks are incomplete or unsuccessful.
8. Check for updates without automatically installing them.

#### Feature 13 — Software Update Management

**Description:**

AppDesk shall allow users to update selected installed software through its respective installation source while providing notifications throughout the update operation.

**Requirements:**

1. Allow users to update individual or multiple selected software components.
2. Update each selected software component through its corresponding supported installation source.
3. Preserve the installation method and scope of the selected software.
4. Prevent unintended updates to unselected software, except required dependency changes disclosed to the user.
5. Inform users about required dependency changes before proceeding.
6. Preserve existing application data, preferences and configurations wherever supported.
7. Obtain necessary system authorization when required.
8. Prevent conflicting update operations.
9. Notify users about all applicable operation states, including:
   - Update initiated.
   - Waiting for authorization.
   - Downloading.
   - Updating.
   - Successfully updated.
   - Partially successful.
   - Failed.
   - Skipped.
   - Cancelled.
   - Restart required.
10. Display individual update results and an overall summary for multiple selected software components.
11. Refresh installed software information and available updates after completion.
12. Allow users to retry failed updates where supported.

Updates shall not automatically switch an application from one installation source to another.

## 3. Non-Functional Requirements

*Features pending discussion and approval.*

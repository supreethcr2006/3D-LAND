import 'package:flutter/material.dart';

import '../../core/network/auth_startup_controller.dart';
import '../../core/network/land_api_service.dart';
import '../../core/theme/app_theme.dart';
import '../create_project/create_project_screen.dart';
import '../dashboard/dashboard_screen.dart';
import '../explore/explore_screen.dart';
import '../projects/projects_screen.dart';
import '../settings/settings_screen.dart';

class AppShell extends StatefulWidget {
  const AppShell({super.key, this.authController, this.apiService});

  final AuthStartupController? authController;
  final LandApiService? apiService;

  @override
  State<AppShell> createState() => _AppShellState();
}

class _AppShellState extends State<AppShell> {
  int _index = 0;

  LandApiService get _service => widget.apiService ?? LandApiService.instance;

  void _openCreate() {
    Navigator.push(
      context,
      MaterialPageRoute(builder: (_) => const CreateProjectScreen()),
    );
  }

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    final pages = [
      DashboardScreen(
        authController: widget.authController,
        apiService: _service,
      ),
      ProjectsScreen(apiService: _service),
      const SizedBox.shrink(),
      const ExploreScreen(),
      const SettingsScreen(),
    ];

    return Scaffold(
      body: IndexedStack(index: _index, children: pages),
      bottomNavigationBar: SafeArea(
        top: false,
        child: Container(
          height: 74,
          decoration: BoxDecoration(
            color: palette.surface,
            border: Border(
              top: BorderSide(color: palette.outline.withValues(alpha: 0.42)),
            ),
          ),
          child: Row(
            children: [
              _NavItem(
                index: 0,
                selectedIndex: _index,
                icon: Icons.home_outlined,
                selectedIcon: Icons.home_rounded,
                label: 'Home',
                onTap: () => setState(() => _index = 0),
              ),
              _NavItem(
                index: 1,
                selectedIndex: _index,
                icon: Icons.folder_outlined,
                selectedIcon: Icons.folder_rounded,
                label: 'Projects',
                onTap: () => setState(() => _index = 1),
              ),
              Expanded(
                child: Center(
                  child: Semantics(
                    label: 'Create project',
                    button: true,
                    child: Material(
                      color: Theme.of(context).colorScheme.primary,
                      shape: const CircleBorder(),
                      elevation: 4,
                      child: InkWell(
                        customBorder: const CircleBorder(),
                        onTap: _openCreate,
                        child: const SizedBox(
                          width: 54,
                          height: 54,
                          child: Icon(
                            Icons.add_rounded,
                            size: 30,
                            color: Colors.black,
                          ),
                        ),
                      ),
                    ),
                  ),
                ),
              ),
              _NavItem(
                index: 3,
                selectedIndex: _index,
                icon: Icons.explore_outlined,
                selectedIcon: Icons.explore_rounded,
                label: 'Explore',
                onTap: () => setState(() => _index = 3),
              ),
              _NavItem(
                index: 4,
                selectedIndex: _index,
                icon: Icons.settings_outlined,
                selectedIcon: Icons.settings_rounded,
                label: 'Settings',
                onTap: () => setState(() => _index = 4),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _NavItem extends StatelessWidget {
  const _NavItem({
    required this.index,
    required this.selectedIndex,
    required this.icon,
    required this.selectedIcon,
    required this.label,
    required this.onTap,
  });

  final int index;
  final int selectedIndex;
  final IconData icon;
  final IconData selectedIcon;
  final String label;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final selected = index == selectedIndex;
    final palette = context.vinyasaPalette;
    final color = selected
        ? Theme.of(context).colorScheme.primary
        : palette.secondaryText;
    return Expanded(
      child: InkWell(
        onTap: onTap,
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(selected ? selectedIcon : icon, color: color, size: 23),
            const SizedBox(height: 4),
            Text(
              label,
              style: Theme.of(context).textTheme.labelSmall?.copyWith(
                color: color,
                fontSize: 10,
                fontWeight: selected ? FontWeight.w700 : FontWeight.w400,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

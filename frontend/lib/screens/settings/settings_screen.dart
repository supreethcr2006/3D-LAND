import 'package:flutter/material.dart';

import '../../core/network/api_config.dart';
import '../../core/network/land_api_service.dart';
import '../../core/theme/app_theme.dart';
import '../../core/theme/vinyasa_components.dart';

class SettingsScreen extends StatefulWidget {
  const SettingsScreen({
    super.key,
    this.showDesktopShell = true,
    this.apiService,
  });

  final bool showDesktopShell;
  final LandApiService? apiService;

  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> {
  LandApiService get _service => widget.apiService ?? LandApiService.instance;

  late Future<bool> _health = _service.checkBackendHealth();

  Future<void> _setAppearance(
    AppearanceController controller,
    VinyasaAppearanceMode mode,
  ) async {
    try {
      await controller.setMode(mode);
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Could not save appearance preference: $error')),
      );
    }
  }

  void _refreshHealth() {
    setState(() {
      _health = _service.checkBackendHealth();
    });
  }

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    final appearance = AppearanceScope.of(context);
    final scaffold = Scaffold(
      appBar: AppBar(
        toolbarHeight: 72,
        title: const Text(
          'Settings',
          style: TextStyle(fontFamily: 'Georgia', fontSize: 28),
        ),
      ),
      body: SafeArea(
        top: false,
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 1120),
            child: ListView(
              padding: const EdgeInsets.fromLTRB(24, 16, 24, 36),
              children: [
                _SettingsSection(
                  title: 'Application',
                  subtitle: 'General application settings.',
                  content: _appearanceControl(appearance),
                  trailing: const _BlueprintPreview(),
                ),
                Divider(
                  height: 1,
                  color: palette.outline.withValues(alpha: .42),
                ),
                _SettingsSection(
                  title: 'Connection',
                  subtitle: 'Backend connection status.',
                  content: _connectionStatus(palette),
                ),
                Divider(
                  height: 1,
                  color: palette.outline.withValues(alpha: .42),
                ),
                _SettingsSection(
                  title: 'About',
                  subtitle: 'Application information.',
                  content: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'App Version',
                        style: Theme.of(context).textTheme.bodyLarge,
                      ),
                      const SizedBox(height: 8),
                      Text(
                        'VINYASA v1.0.0',
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
    return widget.showDesktopShell
        ? VinyasaDesktopShell(activeLabel: 'Settings', child: scaffold)
        : scaffold;
  }

  Widget _appearanceControl(AppearanceController controller) {
    final options = [
      (VinyasaAppearanceMode.light, 'Light', Icons.light_mode_outlined),
      (VinyasaAppearanceMode.dark, 'Dark', Icons.dark_mode_outlined),
      (
        VinyasaAppearanceMode.system,
        'System',
        Icons.settings_brightness_outlined,
      ),
    ];
    return LayoutBuilder(
      builder: (context, constraints) {
        final compact = constraints.maxWidth < 440;
        if (compact) {
          return Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final option in options)
                ChoiceChip(
                  avatar: Icon(option.$3, size: 17),
                  label: Text(option.$2),
                  selected: controller.mode == option.$1,
                  onSelected: (_) => _setAppearance(controller, option.$1),
                ),
            ],
          );
        }
        return SegmentedButton<VinyasaAppearanceMode>(
          segments: [
            for (final option in options)
              ButtonSegment(
                value: option.$1,
                label: Text(option.$2),
                icon: Icon(option.$3),
              ),
          ],
          selected: <VinyasaAppearanceMode>{controller.mode},
          onSelectionChanged: (selection) =>
              _setAppearance(controller, selection.first),
        );
      },
    );
  }

  Widget _connectionStatus(VinyasaPalette palette) {
    return FutureBuilder<bool>(
      future: _health,
      builder: (context, snapshot) {
        final checking = snapshot.connectionState != ConnectionState.done;
        final connected = snapshot.data == true;
        final kind = checking
            ? VinyasaStatusKind.neutral
            : connected
            ? VinyasaStatusKind.success
            : VinyasaStatusKind.error;
        final label = checking
            ? 'Checking…'
            : connected
            ? 'Connected'
            : 'Offline';
        return Wrap(
          crossAxisAlignment: WrapCrossAlignment.center,
          spacing: 12,
          runSpacing: 8,
          children: [
            Icon(
              connected ? Icons.cloud_done_outlined : Icons.circle,
              size: connected ? 21 : 12,
              color: connected ? palette.success : palette.technicalHighlight,
            ),
            Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Backend Status',
                  style: Theme.of(context).textTheme.bodyLarge,
                ),
                const SizedBox(height: 4),
                Text(
                  label,
                  style: Theme.of(context).textTheme.titleMedium?.copyWith(
                    color: connected
                        ? palette.foreground
                        : palette.secondaryText,
                  ),
                ),
                const SizedBox(height: 4),
                ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 390),
                  child: Text(
                    configuredApiUri.toString(),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                ),
                if (snapshot.hasError)
                  Text(
                    snapshot.error.toString(),
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: Theme.of(context).textTheme.bodySmall
                        ?.copyWith(color: palette.error),
                  ),
              ],
            ),
            VinyasaStatus(
              label: checking
                  ? 'CHECKING'
                  : connected
                  ? 'CONNECTED'
                  : 'OFFLINE',
              kind: kind,
            ),
            IconButton(
              tooltip: 'Refresh connection',
              onPressed: checking ? null : _refreshHealth,
              icon: const Icon(Icons.refresh_rounded),
            ),
          ],
        );
      },
    );
  }
}

class _SettingsSection extends StatelessWidget {
  const _SettingsSection({
    required this.title,
    required this.subtitle,
    required this.content,
    this.trailing,
  });

  final String title;
  final String subtitle;
  final Widget content;
  final Widget? trailing;

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return LayoutBuilder(
      builder: (context, constraints) {
        final compact = constraints.maxWidth < 760;
        final heading = Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              title,
              style: Theme.of(context).textTheme.headlineMedium?.copyWith(
                fontFamily: 'Georgia',
                fontSize: 30,
                fontWeight: FontWeight.w500,
              ),
            ),
            const SizedBox(height: 6),
            Text(subtitle, style: Theme.of(context).textTheme.bodyMedium),
          ],
        );
        if (compact) {
          return Padding(
            padding: const EdgeInsets.symmetric(vertical: 22),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                heading,
                const SizedBox(height: 18),
                content,
                if (trailing != null) ...[
                  const SizedBox(height: 18),
                  trailing!,
                ],
              ],
            ),
          );
        }
        return Padding(
          padding: const EdgeInsets.symmetric(vertical: 28),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              SizedBox(width: 285, child: heading),
              Container(
                width: 1,
                height: trailing == null ? 96 : 150,
                margin: const EdgeInsets.only(right: 40),
                color: palette.outline.withValues(alpha: .5),
              ),
              Expanded(child: Center(child: content)),
              if (trailing != null) ...[
                const SizedBox(width: 28),
                SizedBox(width: 285, child: Center(child: trailing)),
              ],
            ],
          ),
        );
      },
    );
  }
}

class _BlueprintPreview extends StatelessWidget {
  const _BlueprintPreview();

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return Container(
      height: 150,
      clipBehavior: Clip.antiAlias,
      decoration: BoxDecoration(
        color: palette.surface,
        border: Border.all(color: palette.outline.withValues(alpha: .55)),
        borderRadius: BorderRadius.circular(8),
      ),
      child: Stack(
        children: [
          Positioned.fill(
            child: CustomPaint(
              painter: _BlueprintPreviewPainter(
                line: palette.technicalHighlight,
              ),
            ),
          ),
          Positioned(
            left: 10,
            bottom: 8,
            child: Text(
              'ILLUSTRATIVE STUDIO PREVIEW',
              style: Theme.of(context).textTheme.labelSmall
                  ?.copyWith(color: palette.secondaryText, fontSize: 8),
            ),
          ),
        ],
      ),
    );
  }
}

class _BlueprintPreviewPainter extends CustomPainter {
  const _BlueprintPreviewPainter({required this.line});

  final Color line;

  @override
  void paint(Canvas canvas, Size size) {
    final grid = Paint()
      ..color = line.withValues(alpha: .16)
      ..strokeWidth = .7;
    for (var index = 1; index < 8; index++) {
      final x = size.width * index / 8;
      final y = size.height * index / 8;
      canvas.drawLine(Offset(x, 0), Offset(x, size.height), grid);
      canvas.drawLine(Offset(0, y), Offset(size.width, y), grid);
    }
    final plotPaint = Paint()
      ..color = line.withValues(alpha: .58)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.2;
    final site = Path()
      ..moveTo(size.width * .22, size.height * .22)
      ..lineTo(size.width * .78, size.height * .18)
      ..lineTo(size.width * .86, size.height * .68)
      ..lineTo(size.width * .32, size.height * .78)
      ..close();
    canvas.drawPath(site, plotPaint);
    for (var row = 0; row < 2; row++) {
      for (var column = 0; column < 3; column++) {
        final left = size.width * (.34 + column * .13);
        final top = size.height * (.34 + row * .18);
        final rect = Rect.fromLTWH(
          left,
          top,
          size.width * .08,
          size.height * .1,
        );
        final block = Path()
          ..moveTo(rect.left, rect.top + 6)
          ..lineTo(rect.left + 6, rect.top)
          ..lineTo(rect.right + 6, rect.top - 2)
          ..lineTo(rect.right, rect.top + 5)
          ..lineTo(rect.right, rect.bottom)
          ..lineTo(rect.left, rect.bottom)
          ..close();
        canvas.drawPath(block, plotPaint);
      }
    }
  }

  @override
  bool shouldRepaint(covariant _BlueprintPreviewPainter oldDelegate) =>
      oldDelegate.line != line;
}

import 'package:flutter/material.dart';

import 'app_theme.dart';

class VinyasaDesktopShell extends StatelessWidget {
  const VinyasaDesktopShell({
    super.key,
    required this.child,
    required this.activeLabel,
    this.workflow = false,
    this.customDestinations,
    this.destinationActions,
  });

  final Widget child;
  final String activeLabel;
  final bool workflow;
  final List<(String, String)>? customDestinations;
  final Map<String, VoidCallback>? destinationActions;

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    final destinations =
        customDestinations ??
        (workflow
            ? const [
                ('1', 'Define project'),
                ('2', 'Locate boundary'),
                ('3', 'Analyze site'),
                ('4', 'Optimize layout'),
                ('5', 'Visualize 3D'),
              ]
            : const [
                ('', 'Home'),
                ('', 'Projects'),
                ('', 'Explore'),
                ('', 'Settings'),
              ]);
    return LayoutBuilder(
      builder: (context, constraints) {
        if (constraints.maxWidth < 900) return child;
        return Scaffold(
          body: Row(
            children: [
              Container(
                width: 210,
                decoration: BoxDecoration(
                  color: palette.surface,
                  border: Border(
                    right: BorderSide(
                      color: palette.outline.withValues(alpha: 0.42),
                    ),
                  ),
                ),
                child: SafeArea(
                  child: Padding(
                    padding: const EdgeInsets.fromLTRB(12, 16, 12, 12),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        const Text(
                          'VINYASA',
                          style: TextStyle(
                            letterSpacing: 2.8,
                            fontWeight: FontWeight.w800,
                          ),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          'LAND STUDIO',
                          style: Theme.of(context).textTheme.labelSmall
                              ?.copyWith(
                                color: palette.technicalHighlight,
                                letterSpacing: 1.2,
                              ),
                        ),
                        const SizedBox(height: 18),
                        TextButton.icon(
                          onPressed: () => Navigator.maybePop(context),
                          icon: const Icon(Icons.arrow_back_rounded, size: 18),
                          label: const Text('Back'),
                          style: TextButton.styleFrom(
                            alignment: Alignment.centerLeft,
                            foregroundColor: palette.secondaryText,
                          ),
                        ),
                        const SizedBox(height: 8),
                        for (final destination in destinations)
                          Padding(
                            padding: const EdgeInsets.symmetric(vertical: 3),
                            child: Material(
                              color: destination.$2 == activeLabel
                                  ? Theme.of(context).colorScheme.primary
                                        .withValues(alpha: 0.12)
                                  : Colors.transparent,
                              borderRadius: BorderRadius.circular(
                                VinyasaRadii.sm,
                              ),
                              child: InkWell(
                                onTap: destinationActions?[destination.$2],
                                borderRadius: BorderRadius.circular(
                                  VinyasaRadii.sm,
                                ),
                                child: Container(
                                  constraints: const BoxConstraints(
                                    minHeight: 42,
                                  ),
                                  padding: const EdgeInsets.symmetric(
                                    horizontal: 10,
                                  ),
                                  alignment: Alignment.centerLeft,
                                  child: Row(
                                    children: [
                                      if (workflow) ...[
                                        CircleAvatar(
                                          radius: 11,
                                          backgroundColor:
                                              destination.$2 == activeLabel
                                              ? Theme.of(context)
                                                    .colorScheme
                                                    .primary
                                              : palette.outline,
                                          foregroundColor: Colors.black,
                                          child: Text(
                                            destination.$1,
                                            style: const TextStyle(
                                              fontSize: 10,
                                              fontWeight: FontWeight.w800,
                                            ),
                                          ),
                                        ),
                                        const SizedBox(width: 8),
                                      ],
                                      Expanded(
                                        child: Text(
                                          destination.$2,
                                          style: Theme.of(context)
                                              .textTheme
                                              .labelLarge,
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                              ),
                            ),
                          ),
                      ],
                    ),
                  ),
                ),
              ),
              Expanded(child: child),
            ],
          ),
        );
      },
    );
  }
}

class VinyasaPanel extends StatelessWidget {
  const VinyasaPanel({
    super.key,
    required this.child,
    this.padding = const EdgeInsets.all(VinyasaSpacing.lg),
  });

  final Widget child;
  final EdgeInsetsGeometry padding;

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return Container(
      padding: padding,
      decoration: BoxDecoration(
        color: palette.elevatedSurface,
        borderRadius: BorderRadius.circular(VinyasaRadii.md),
        border: Border.all(color: palette.outline.withValues(alpha: 0.45)),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(
              alpha: Theme.of(context).brightness == Brightness.dark
                  ? 0.2
                  : 0.07,
            ),
            blurRadius: 12,
            offset: const Offset(0, 4),
          ),
        ],
      ),
      child: child,
    );
  }
}

class VinyasaSectionHeader extends StatelessWidget {
  const VinyasaSectionHeader({super.key, required this.title, this.trailing});

  final String title;
  final Widget? trailing;

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return Row(
      children: [
        Container(
          width: 3,
          height: 18,
          color: palette.outline,
          margin: const EdgeInsets.only(right: VinyasaSpacing.sm),
        ),
        Expanded(
          child: Text(
            title.toUpperCase(),
            style: Theme.of(context).textTheme.titleMedium,
          ),
        ),
        if (trailing != null) trailing!,
      ],
    );
  }
}

class VinyasaStatus extends StatelessWidget {
  const VinyasaStatus({
    super.key,
    required this.label,
    this.kind = VinyasaStatusKind.neutral,
  });

  final String label;
  final VinyasaStatusKind kind;

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    final color = switch (kind) {
      VinyasaStatusKind.success => palette.success,
      VinyasaStatusKind.warning => palette.warning,
      VinyasaStatusKind.error => palette.error,
      VinyasaStatusKind.neutral => palette.secondaryText,
    };
    return Container(
      padding: const EdgeInsets.symmetric(
        horizontal: VinyasaSpacing.sm,
        vertical: VinyasaSpacing.xs,
      ),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.14),
        borderRadius: BorderRadius.circular(VinyasaRadii.sm),
        border: Border.all(color: color.withValues(alpha: 0.55)),
      ),
      child: Text(
        label,
        style: Theme.of(context).textTheme.labelSmall
            ?.copyWith(color: color, fontWeight: FontWeight.w700),
      ),
    );
  }
}

enum VinyasaStatusKind { neutral, success, warning, error }

class VinyasaMeasurement extends StatelessWidget {
  const VinyasaMeasurement({
    super.key,
    required this.label,
    required this.value,
  });

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: Theme.of(context).textTheme.bodySmall),
        const SizedBox(height: VinyasaSpacing.xs),
        Text(
          value,
          style: Theme.of(context).textTheme.labelSmall?.copyWith(
            color: context.vinyasaPalette.technicalHighlight,
            fontWeight: FontWeight.w700,
          ),
        ),
      ],
    );
  }
}

class VinyasaPrimaryButton extends StatelessWidget {
  const VinyasaPrimaryButton({
    super.key,
    required this.label,
    required this.onPressed,
    this.icon,
    this.expand = true,
  });

  final String label;
  final VoidCallback? onPressed;
  final IconData? icon;
  final bool expand;

  @override
  Widget build(BuildContext context) {
    final button = icon == null
        ? FilledButton(onPressed: onPressed, child: Text(label))
        : FilledButton.icon(
            onPressed: onPressed,
            icon: Icon(icon),
            label: Text(label),
          );
    return expand ? SizedBox(width: double.infinity, child: button) : button;
  }
}

class VinyasaSecondaryButton extends StatelessWidget {
  const VinyasaSecondaryButton({
    super.key,
    required this.label,
    required this.onPressed,
    this.icon,
  });

  final String label;
  final VoidCallback? onPressed;
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    return icon == null
        ? OutlinedButton(onPressed: onPressed, child: Text(label))
        : OutlinedButton.icon(
            onPressed: onPressed,
            icon: Icon(icon),
            label: Text(label),
          );
  }
}

class VinyasaActionIconButton extends StatelessWidget {
  const VinyasaActionIconButton({
    super.key,
    required this.icon,
    required this.tooltip,
    required this.onPressed,
  });

  final IconData icon;
  final String tooltip;
  final VoidCallback? onPressed;

  @override
  Widget build(BuildContext context) {
    return IconButton(
      tooltip: tooltip,
      onPressed: onPressed,
      icon: Icon(icon),
      color: context.vinyasaPalette.secondaryText,
    );
  }
}

class VinyasaInputField extends StatelessWidget {
  const VinyasaInputField({
    super.key,
    required this.label,
    this.controller,
    this.hint,
    this.validator,
    this.keyboardType,
    this.maxLines = 1,
    this.enabled = true,
    this.prefixIcon,
    this.onChanged,
  });

  final String label;
  final TextEditingController? controller;
  final String? hint;
  final String? Function(String?)? validator;
  final TextInputType? keyboardType;
  final int maxLines;
  final bool enabled;
  final Widget? prefixIcon;
  final ValueChanged<String>? onChanged;

  @override
  Widget build(BuildContext context) {
    return TextFormField(
      controller: controller,
      validator: validator,
      keyboardType: keyboardType,
      maxLines: maxLines,
      enabled: enabled,
      onChanged: onChanged,
      decoration: InputDecoration(
        labelText: label,
        hintText: hint,
        prefixIcon: prefixIcon,
      ),
    );
  }
}

class VinyasaSelectField<T> extends StatelessWidget {
  const VinyasaSelectField({
    super.key,
    required this.value,
    required this.items,
    required this.onChanged,
    required this.label,
  });

  final T? value;
  final List<DropdownMenuItem<T>> items;
  final ValueChanged<T?>? onChanged;
  final String label;

  @override
  Widget build(BuildContext context) {
    return DropdownButtonFormField<T>(
      initialValue: value,
      items: items,
      onChanged: onChanged,
      decoration: InputDecoration(labelText: label),
    );
  }
}

class VinyasaSelectionToggle extends StatelessWidget {
  const VinyasaSelectionToggle({
    super.key,
    required this.title,
    required this.value,
    required this.onChanged,
    this.subtitle,
  });

  final String title;
  final String? subtitle;
  final bool value;
  final ValueChanged<bool?>? onChanged;

  @override
  Widget build(BuildContext context) {
    return CheckboxListTile(
      contentPadding: EdgeInsets.zero,
      title: Text(title),
      subtitle: subtitle == null ? null : Text(subtitle!),
      value: value,
      onChanged: onChanged,
      controlAffinity: ListTileControlAffinity.leading,
    );
  }
}

class VinyasaLoadingState extends StatelessWidget {
  const VinyasaLoadingState({
    super.key,
    this.label = 'Loading',
    this.inline = false,
  });

  final String label;
  final bool inline;

  @override
  Widget build(BuildContext context) {
    final content = Row(
      mainAxisSize: inline ? MainAxisSize.min : MainAxisSize.max,
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        const SizedBox(
          width: 20,
          height: 20,
          child: CircularProgressIndicator(strokeWidth: 2),
        ),
        const SizedBox(width: VinyasaSpacing.md),
        Flexible(child: Text(label)),
      ],
    );
    return inline
        ? content
        : Center(
            child: Padding(
              padding: const EdgeInsets.all(VinyasaSpacing.xxl),
              child: content,
            ),
          );
  }
}

class VinyasaEmptyState extends StatelessWidget {
  const VinyasaEmptyState({
    super.key,
    required this.title,
    required this.message,
    this.icon = Icons.layers_outlined,
    this.action,
  });

  final String title;
  final String message;
  final IconData icon;
  final Widget? action;

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(VinyasaSpacing.xxxl),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 36, color: palette.secondaryText),
            const SizedBox(height: VinyasaSpacing.lg),
            Text(title, style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: VinyasaSpacing.sm),
            Text(
              message,
              textAlign: TextAlign.center,
              style: Theme.of(context).textTheme.bodyMedium,
            ),
            if (action != null) ...[
              const SizedBox(height: VinyasaSpacing.xl),
              action!,
            ],
          ],
        ),
      ),
    );
  }
}

class VinyasaErrorState extends StatelessWidget {
  const VinyasaErrorState({
    super.key,
    required this.title,
    required this.message,
    this.onRetry,
    this.retryLabel = 'Try again',
  });

  final String title;
  final String message;
  final VoidCallback? onRetry;
  final String retryLabel;

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(VinyasaSpacing.xxxl),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.error_outline, size: 36, color: palette.error),
            const SizedBox(height: VinyasaSpacing.lg),
            Text(title, style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: VinyasaSpacing.sm),
            Text(
              message,
              textAlign: TextAlign.center,
              style: Theme.of(context).textTheme.bodyMedium,
            ),
            if (onRetry != null) ...[
              const SizedBox(height: VinyasaSpacing.lg),
              TextButton(onPressed: onRetry, child: Text(retryLabel)),
            ],
          ],
        ),
      ),
    );
  }
}

class VinyasaFeedback {
  const VinyasaFeedback._();

  static void showMessage(BuildContext context, String message) {
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(message)));
  }

  static Future<bool> confirm({
    required BuildContext context,
    required String title,
    required String message,
    String confirmLabel = 'Continue',
  }) async {
    return await showDialog<bool>(
          context: context,
          builder: (context) => AlertDialog(
            title: Text(title),
            content: Text(message),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(context, false),
                child: const Text('Cancel'),
              ),
              FilledButton(
                onPressed: () => Navigator.pop(context, true),
                child: Text(confirmLabel),
              ),
            ],
          ),
        ) ??
        false;
  }
}

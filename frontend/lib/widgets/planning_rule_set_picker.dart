import 'package:flutter/material.dart';

import '../core/network/land_api_service.dart';
import '../core/theme/app_theme.dart';

class PlanningRuleSetPicker extends StatefulWidget {
  const PlanningRuleSetPicker({
    required this.value,
    required this.onChanged,
    this.enabled = true,
    this.service,
    super.key,
  });

  final String value;
  final ValueChanged<String> onChanged;
  final bool enabled;
  final LandApiService? service;

  @override
  State<PlanningRuleSetPicker> createState() => _PlanningRuleSetPickerState();
}

class _PlanningRuleSetPickerState extends State<PlanningRuleSetPicker> {
  LandApiService get _service => widget.service ?? LandApiService.instance;

  late Future<List<String>> _ruleSets;
  Future<Map<String, dynamic>>? _ruleDetails;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void didUpdateWidget(covariant PlanningRuleSetPicker oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.value != widget.value ||
        oldWidget.service != widget.service) {
      _loadDetails();
    }
  }

  void _load() {
    _ruleSets = _service.getPlanningRuleSets();
    _ruleDetails = null;
  }

  void _loadDetails() {
    _ruleDetails = _service.getPlanningRuleSet(widget.value);
  }

  void _retry() {
    setState(_load);
  }

  @override
  Widget build(BuildContext context) => FutureBuilder<List<String>>(
    future: _ruleSets,
    builder: (context, snapshot) {
      if (snapshot.hasError) {
        return Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'Could not load planning rule sets: ${snapshot.error}',
              style: const TextStyle(color: AppTheme.errorColor, fontSize: 12),
            ),
            TextButton.icon(
              onPressed: widget.enabled ? _retry : null,
              icon: const Icon(Icons.refresh),
              label: const Text('Retry rule-set lookup'),
            ),
          ],
        );
      }
      if (!snapshot.hasData) {
        return const Padding(
          padding: EdgeInsets.symmetric(vertical: 8),
          child: LinearProgressIndicator(),
        );
      }

      final ruleSets = snapshot.data!;
      final selectedValue = ruleSets.contains(widget.value)
          ? widget.value
          : ruleSets.contains('structural')
          ? 'structural'
          : ruleSets.first;
      final selectionWasUnavailable = selectedValue != widget.value;
      if (selectionWasUnavailable) {
        WidgetsBinding.instance.addPostFrameCallback((_) {
          if (mounted && widget.value != selectedValue) {
            widget.onChanged(selectedValue);
          }
        });
      } else if (_ruleDetails == null) {
        WidgetsBinding.instance.addPostFrameCallback((_) {
          if (mounted && _ruleDetails == null) {
            setState(() {
              _loadDetails();
            });
          }
        });
      }
      return Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          DropdownButtonFormField<String>(
            value: selectedValue,
            decoration: const InputDecoration(
              labelText: 'Government rule set',
              prefixIcon: Icon(Icons.gavel_outlined),
            ),
            items: ruleSets
                .map(
                  (ruleSet) => DropdownMenuItem(
                    value: ruleSet,
                    child: Text(_labelFor(ruleSet)),
                  ),
                )
                .toList(),
            onChanged: !widget.enabled
                ? null
                : (value) {
                    if (value != null) widget.onChanged(value);
                  },
          ),
          if (selectionWasUnavailable)
            const Padding(
              padding: EdgeInsets.only(top: 6),
              child: Text(
                'The previous rule set is unavailable; using the backend-listed default.',
                style: TextStyle(color: AppTheme.errorColor, fontSize: 12),
              ),
            )
          else if (_ruleDetails != null)
            FutureBuilder<Map<String, dynamic>>(
              future: _ruleDetails!,
              builder: (context, detailsSnapshot) {
                if (detailsSnapshot.hasError) {
                  return Padding(
                    padding: const EdgeInsets.only(top: 6),
                    child: Wrap(
                      crossAxisAlignment: WrapCrossAlignment.center,
                      children: [
                        Text(
                          'Could not load rule-set details: ${detailsSnapshot.error}',
                          style: const TextStyle(
                            color: AppTheme.errorColor,
                            fontSize: 12,
                          ),
                        ),
                        TextButton(
                          onPressed: widget.enabled
                              ? () => setState(_loadDetails)
                              : null,
                          child: const Text('Retry'),
                        ),
                      ],
                    ),
                  );
                }
                if (!detailsSnapshot.hasData) {
                  return const Padding(
                    padding: EdgeInsets.only(top: 6),
                    child: LinearProgressIndicator(),
                  );
                }
                final details = detailsSnapshot.data!;
                final label = details['label'];
                final status = details['status'];
                final note = details['note'];
                return Padding(
                  padding: const EdgeInsets.only(top: 6),
                  child: Text(
                    [
                      if (label is String) label,
                      if (status is String) 'Status: $status',
                      if (note is String) note,
                    ].join(' · '),
                    style: const TextStyle(
                      color: AppTheme.secondaryColor,
                      fontSize: 11,
                    ),
                  ),
                );
              },
            )
          else
            const Padding(
              padding: EdgeInsets.only(top: 6),
              child: LinearProgressIndicator(),
            ),
        ],
      );
    },
  );

  String _labelFor(String ruleSet) {
    switch (ruleSet) {
      case 'structural':
        return 'Structural checks only';
      case 'karnataka_2025_outside_lpa':
        return 'Karnataka outside declared LPA';
      case 'bengaluru_bda_declared_lpa':
        return 'Bengaluru / BDA declared LPA';
      case 'other_declared_lpa':
        return 'Other declared LPA';
      case 'india_central':
        return 'India-wide central guidance';
      default:
        return ruleSet.replaceAll('_', ' ');
    }
  }
}

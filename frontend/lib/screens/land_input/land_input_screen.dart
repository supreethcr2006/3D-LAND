import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../../core/network/land_api_service.dart';
import '../../widgets/planning_rule_set_picker.dart';
import '../results/land_results_screen.dart';

class LandInputScreen extends StatefulWidget {
  const LandInputScreen({super.key, this.initialProjectName});

  final String? initialProjectName;

  @override
  State<LandInputScreen> createState() => _LandInputScreenState();
}

class _LandInputScreenState extends State<LandInputScreen> {
  final _formKey = GlobalKey<FormState>();

  final _projectNameController = TextEditingController();
  final _areaController = TextEditingController();
  final _lengthController = TextEditingController();
  final _widthController = TextEditingController();
  final _plotLengthController = TextEditingController();
  final _plotWidthController = TextEditingController();
  final _roadWidthController = TextEditingController();
  final _coordinatesController = TextEditingController();
  final _setbackController = TextEditingController(text: '1');
  final _openSpaceController = TextEditingController(text: '10');
  final _plotCountController = TextEditingController();
  final _landTypeController = TextEditingController(text: 'residential');
  bool _isSubmitting = false;
  String? _error;
  String _orientation = 'auto';
  String _ruleSet = 'structural';
  String _planningArea = 'unknown';

  @override
  void initState() {
    super.initState();
    _projectNameController.text = widget.initialProjectName ?? '';
  }

  @override
  void dispose() {
    _projectNameController.dispose();
    _areaController.dispose();
    _lengthController.dispose();
    _widthController.dispose();
    _plotLengthController.dispose();
    _plotWidthController.dispose();
    _roadWidthController.dispose();
    _coordinatesController.dispose();
    _setbackController.dispose();
    _openSpaceController.dispose();
    _plotCountController.dispose();
    _landTypeController.dispose();

    super.dispose();
  }

  // ------------------------------------------------------------
  // INPUT FIELD
  // ------------------------------------------------------------

  Widget _buildInputField({
    required String label,
    required String hint,
    required TextEditingController controller,
    required IconData icon,
    TextInputType keyboardType = TextInputType.text,
    bool isRequired = true,
    bool allowZero = false,
    double? maximum,
  }) {
    final palette = context.vinyasaPalette;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: TextStyle(
            color: palette.foreground,
            fontWeight: FontWeight.w600,
            fontSize: 14,
          ),
        ),
        const SizedBox(height: 9),
        TextFormField(
          controller: controller,
          keyboardType: keyboardType,
          style: TextStyle(color: palette.foreground),
          decoration: InputDecoration(
            hintText: hint,
            prefixIcon: Icon(icon, color: palette.secondaryText),
            filled: true,
            fillColor: palette.surface,
            hintStyle: TextStyle(color: palette.secondaryText, fontSize: 13),
            border: OutlineInputBorder(
              borderRadius: BorderRadius.circular(12),
              borderSide: BorderSide.none,
            ),
          ),
          validator: (value) {
            final text = value?.trim() ?? '';
            if (isRequired && text.isEmpty) {
              return 'Please enter $label';
            }

            if (keyboardType ==
                const TextInputType.numberWithOptions(decimal: true)) {
              if (!isRequired && text.isEmpty) {
                return null;
              }
              final number = double.tryParse(text);

              if (number == null ||
                  (allowZero ? number < 0 : number <= 0) ||
                  (maximum != null && number > maximum)) {
                return 'Enter a valid value within the supported range';
              }
            }

            return null;
          },
        ),
      ],
    );
  }

  // ------------------------------------------------------------
  // SECTION TITLE
  // ------------------------------------------------------------

  Widget _buildSectionTitle(String title, String subtitle) {
    final palette = context.vinyasaPalette;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          title,
          style: TextStyle(
            fontSize: 19,
            fontWeight: FontWeight.bold,
            color: palette.foreground,
          ),
        ),
        const SizedBox(height: 5),
        Text(
          subtitle,
          style: TextStyle(fontSize: 13, color: palette.secondaryText),
        ),
      ],
    );
  }

  // ------------------------------------------------------------
  // SUBMIT FORM AND CALCULATE LAND PLAN
  // ------------------------------------------------------------

  Future<void> _submitForm() async {
    if (!_formKey.currentState!.validate()) {
      return;
    }
    final plotCountText = _plotCountController.text.trim();
    final requestedPlotCount = plotCountText.isEmpty
        ? null
        : int.tryParse(plotCountText);
    if (plotCountText.isNotEmpty &&
        (requestedPlotCount == null || requestedPlotCount < 1)) {
      setState(() {
        _error = 'Requested plot count must be a positive whole number.';
      });
      return;
    }

    final coordinates = <List<double>>[];
    final lines = _coordinatesController.text
        .split(RegExp(r'[\r\n]+'))
        .map((line) => line.trim())
        .where((line) => line.isNotEmpty);
    for (final line in lines) {
      if (line.toLowerCase() == 'longitude,latitude') continue;
      final values = line.split(',');
      if (values.length != 2) {
        setState(() {
          _error = 'Enter one longitude,latitude pair per line.';
        });
        return;
      }
      final longitude = double.tryParse(values[0].trim());
      final latitude = double.tryParse(values[1].trim());
      if (longitude == null ||
          latitude == null ||
          !longitude.isFinite ||
          !latitude.isFinite ||
          longitude < -180 ||
          longitude > 180 ||
          latitude < -90 ||
          latitude > 90) {
        setState(() {
          _error =
              'Coordinates must be valid EPSG:4326 longitude,latitude values.';
        });
        return;
      }
      coordinates.add([longitude, latitude]);
    }
    if (coordinates.length < 3) {
      setState(() {
        _error = 'Enter at least three boundary points (four rows including closure).';
      });
      return;
    }
    if (coordinates.first[0] != coordinates.last[0] ||
        coordinates.first[1] != coordinates.last[1]) {
      coordinates.add(List<double>.from(coordinates.first));
    }

    final requirements = LandPlanningRequirements(
      plotWidth: double.parse(_plotWidthController.text.trim()),
      plotLength: double.parse(_plotLengthController.text.trim()),
      roadWidth: double.parse(_roadWidthController.text.trim()),
      setbackDistance: double.parse(_setbackController.text.trim()),
      openSpacePercentage: double.parse(_openSpaceController.text.trim()),
      preferredOrientation: _orientation,
      requestedPlotCount: requestedPlotCount,
      landType: _landTypeController.text.trim(),
      governmentRuleSet: _ruleSet,
      planningArea: _planningArea,
    );
    setState(() {
      _isSubmitting = true;
      _error = null;
    });
    try {
      final result = await LandApiService.instance.createLand(
        coordinates: coordinates,
        name: _projectNameController.text.trim(),
        requirements: requirements,
      );
      if (!mounted) return;
      await Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => LandResultsScreen(
            result: result,
            coordinates: coordinates,
            requirements: requirements,
          ),
        ),
      );
    } on LandApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    } catch (error) {
      if (mounted)
        setState(() => _error = 'Could not generate the layout: $error');
    } finally {
      if (mounted) setState(() => _isSubmitting = false);
    }
  }

  // ------------------------------------------------------------
  // MAIN SCREEN
  // ------------------------------------------------------------

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return Scaffold(
      key: const ValueKey('vinyasa-manual-coordinates'),
      appBar: AppBar(title: const Text('Land Details')),
      body: SafeArea(
        child: Form(
          key: _formKey,
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                // ------------------------------------------------
                // HEADER
                // ------------------------------------------------

                Text(
                  'Enter Your Land Details',
                  style: TextStyle(
                    fontSize: 25,
                    fontWeight: FontWeight.bold,
                    color: palette.foreground,
                  ),
                ),

                const SizedBox(height: 8),

                Text(
                  'Provide the basic information about your land '
                  'to begin planning.',
                  style: TextStyle(
                    fontSize: 14,
                    height: 1.5,
                    color: palette.secondaryText,
                  ),
                ),

                const SizedBox(height: 28),

                // ------------------------------------------------
                // PROJECT INFORMATION
                // ------------------------------------------------
                _buildSectionTitle(
                  'Project Information',
                  'Give your land project a name.',
                ),

                const SizedBox(height: 18),

                _buildInputField(
                  label: 'Project Name',
                  hint: 'e.g. Green Valley Layout',
                  controller: _projectNameController,
                  icon: Icons.drive_file_rename_outline,
                ),

                const SizedBox(height: 28),

                _buildSectionTitle(
                  'Land Boundary',
                  'Enter geographic boundary coordinates as longitude,latitude, one pair per line.',
                ),
                const SizedBox(height: 18),
                TextFormField(
                  controller: _coordinatesController,
                  minLines: 4,
                  maxLines: 7,
                  keyboardType: TextInputType.multiline,
                  style: TextStyle(color: palette.foreground),
                  decoration: InputDecoration(
                    hintText: 'longitude,latitude\n77.5945,12.9715\n77.5955,12.9715\n77.5955,12.9725',
                    filled: true,
                    fillColor: palette.surface,
                    border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(12),
                      borderSide: BorderSide.none,
                    ),
                  ),
                  validator: (value) => value == null || value.trim().isEmpty
                      ? 'Enter the land boundary coordinates'
                      : null,
                ),
                if (_error != null) ...[
                  const SizedBox(height: 12),
                  Container(
                    width: double.infinity,
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: palette.error.withValues(alpha: 0.12),
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: Text(
                      _error!,
                      style: TextStyle(color: palette.error),
                    ),
                  ),
                ],
                const SizedBox(height: 28),

                // ------------------------------------------------
                // LAND DIMENSIONS
                // ------------------------------------------------
                _buildSectionTitle(
                  'Land Dimensions',
                  'Optional reference measurements; the submitted boundary determines the actual area.',
                ),

                const SizedBox(height: 18),

                _buildInputField(
                  label: 'Land Area (m²)',
                  hint: 'e.g. 5000',
                  controller: _areaController,
                  icon: Icons.square_foot,
                  isRequired: false,
                  keyboardType: const TextInputType.numberWithOptions(
                    decimal: true,
                  ),
                ),

                const SizedBox(height: 18),

                Row(
                  children: [
                    Expanded(
                      child: _buildInputField(
                        label: 'Length (m)',
                        hint: 'e.g. 100',
                        controller: _lengthController,
                        icon: Icons.straighten,
                        isRequired: false,
                        keyboardType: const TextInputType.numberWithOptions(
                          decimal: true,
                        ),
                      ),
                    ),
                    const SizedBox(width: 14),
                    Expanded(
                      child: _buildInputField(
                        label: 'Width (m)',
                        hint: 'e.g. 50',
                        controller: _widthController,
                        icon: Icons.square_foot,
                        isRequired: false,
                        keyboardType: const TextInputType.numberWithOptions(
                          decimal: true,
                        ),
                      ),
                    ),
                  ],
                ),

                const SizedBox(height: 28),

                // ------------------------------------------------
                // PLOT REQUIREMENTS
                // ------------------------------------------------
                _buildSectionTitle(
                  'Plot Requirements',
                  'Specify the preferred dimensions of individual plots.',
                ),

                const SizedBox(height: 18),

                Row(
                  children: [
                    Expanded(
                      child: _buildInputField(
                        label: 'Plot Length (m)',
                        hint: 'e.g. 15',
                        controller: _plotLengthController,
                        icon: Icons.straighten,
                        keyboardType: const TextInputType.numberWithOptions(
                          decimal: true,
                        ),
                      ),
                    ),
                    const SizedBox(width: 14),
                    Expanded(
                      child: _buildInputField(
                        label: 'Plot Width (m)',
                        hint: 'e.g. 10',
                        controller: _plotWidthController,
                        icon: Icons.square_foot,
                        keyboardType: const TextInputType.numberWithOptions(
                          decimal: true,
                        ),
                      ),
                    ),
                  ],
                ),

                const SizedBox(height: 28),

                // ------------------------------------------------
                // INFRASTRUCTURE REQUIREMENTS
                // ------------------------------------------------
                _buildSectionTitle(
                  'Infrastructure Requirements',
                  'Set the preferred road width.',
                ),

                const SizedBox(height: 18),

                _buildInputField(
                  label: 'Road Width (m)',
                  hint: 'e.g. 9',
                  controller: _roadWidthController,
                  icon: Icons.add_road,
                  keyboardType: const TextInputType.numberWithOptions(
                    decimal: true,
                  ),
                ),

                const SizedBox(height: 18),
                _buildInputField(
                  label: 'Setback Distance (m)',
                  hint: 'e.g. 1',
                  controller: _setbackController,
                  icon: Icons.border_outer,
                  keyboardType: const TextInputType.numberWithOptions(
                    decimal: true,
                  ),
                  allowZero: true,
                ),
                const SizedBox(height: 18),
                _buildInputField(
                  label: 'Open Space (%)',
                  hint: '0 to 100',
                  controller: _openSpaceController,
                  icon: Icons.park_outlined,
                  keyboardType: const TextInputType.numberWithOptions(
                    decimal: true,
                  ),
                  allowZero: true,
                  maximum: 100,
                ),
                const SizedBox(height: 18),
                DropdownButtonFormField<String>(
                  value: _orientation,
                  decoration: const InputDecoration(
                    labelText: 'Plot orientation',
                  ),
                  items: const [
                    DropdownMenuItem(value: 'auto', child: Text('Automatic')),
                    DropdownMenuItem(value: 'normal', child: Text('Normal')),
                    DropdownMenuItem(value: 'rotated', child: Text('Rotated')),
                  ],
                  onChanged: _isSubmitting
                      ? null
                      : (value) {
                          if (value != null) {
                            setState(() => _orientation = value);
                          }
                        },
                ),
                const SizedBox(height: 18),
                _buildInputField(
                  label: 'Requested Plot Count',
                  hint: 'Optional, e.g. 12',
                  controller: _plotCountController,
                  icon: Icons.grid_view,
                  isRequired: false,
                  keyboardType: TextInputType.number,
                ),
                const SizedBox(height: 18),
                _buildInputField(
                  label: 'Land Type',
                  hint: 'e.g. residential',
                  controller: _landTypeController,
                  icon: Icons.home_work_outlined,
                  isRequired: false,
                ),
                const SizedBox(height: 18),
                PlanningRuleSetPicker(
                  value: _ruleSet,
                  enabled: !_isSubmitting,
                  onChanged: (value) => setState(() => _ruleSet = value),
                ),
                const SizedBox(height: 18),
                DropdownButtonFormField<String>(
                  value: _planningArea,
                  decoration: const InputDecoration(
                    labelText: 'Applicable planning area',
                    prefixIcon: Icon(Icons.location_city_outlined),
                  ),
                  items: const [
                    DropdownMenuItem(value: 'unknown', child: Text('Unknown')),
                    DropdownMenuItem(
                      value: 'karnataka_outside_lpa',
                      child: Text('Karnataka outside declared LPA'),
                    ),
                    DropdownMenuItem(
                      value: 'bengaluru_bda_declared_lpa',
                      child: Text('Bengaluru / BDA declared LPA'),
                    ),
                    DropdownMenuItem(
                      value: 'other_declared_lpa',
                      child: Text('Other declared LPA'),
                    ),
                    DropdownMenuItem(
                      value: 'india_central',
                      child: Text('India-wide central jurisdiction'),
                    ),
                  ],
                  onChanged: _isSubmitting
                      ? null
                      : (value) {
                          if (value != null) {
                            setState(() => _planningArea = value);
                          }
                        },
                ),
                const SizedBox(height: 8),
                Text(
                  'Rule sets are not legally enforced unless their source and applicability are verified.',
                  style: TextStyle(color: palette.secondaryText, fontSize: 12),
                ),

                const SizedBox(height: 32),

                // ------------------------------------------------
                // CONTINUE BUTTON
                // ------------------------------------------------
                SizedBox(
                  width: double.infinity,
                  height: 54,
                  child: ElevatedButton.icon(
                    onPressed: _isSubmitting ? null : _submitForm,
                    icon: _isSubmitting
                        ? const SizedBox.square(
                            dimension: 18,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          )
                        : const Icon(Icons.view_in_ar),
                    label: Text(
                      _isSubmitting ? 'Generating...' : 'Generate Layout',
                      style: TextStyle(
                        fontSize: 16,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    style: ElevatedButton.styleFrom(
                      backgroundColor: Theme.of(context).colorScheme.primary,
                      foregroundColor: Theme.of(context).colorScheme.onPrimary,
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(14),
                      ),
                    ),
                  ),
                ),

                const SizedBox(height: 24),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../../core/theme/vinyasa_components.dart';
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
  final List<TextEditingController> _latitudeControllers = [
    TextEditingController(),
    TextEditingController(),
    TextEditingController(),
  ];
  final List<TextEditingController> _longitudeControllers = [
    TextEditingController(),
    TextEditingController(),
    TextEditingController(),
  ];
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
    for (final controller in _latitudeControllers) {
      controller.dispose();
    }
    for (final controller in _longitudeControllers) {
      controller.dispose();
    }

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
    final coordinateLines = <String>[];
    for (var i = 0; i < _longitudeControllers.length; i++) {
      final longitude = _longitudeControllers[i].text.trim();
      final latitude = _latitudeControllers[i].text.trim();
      if (longitude.isNotEmpty || latitude.isNotEmpty) {
        coordinateLines.add('$longitude,$latitude');
      }
    }
    _coordinatesController.text = coordinateLines.join('\n');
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
    final unique = <String>{};
    for (final coordinate in coordinates) {
      unique.add('${coordinate[0]},${coordinate[1]}');
    }
    if (unique.length != coordinates.length) {
      setState(() => _error = 'Duplicate coordinates are not allowed.');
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

  Widget _coordinateTable(VinyasaPalette palette) {
    void syncPreview() {
      final lines = <String>[];
      for (var i = 0; i < _longitudeControllers.length; i++) {
        final longitude = _longitudeControllers[i].text.trim();
        final latitude = _latitudeControllers[i].text.trim();
        if (longitude.isNotEmpty || latitude.isNotEmpty) {
          lines.add('$longitude,$latitude');
        }
      }
      _coordinatesController.text = lines.join('\n');
      setState(() {});
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
          decoration: BoxDecoration(
            color: palette.elevatedSurface,
            border: Border(bottom: BorderSide(color: palette.outline)),
          ),
          child: const Row(
            children: [
              SizedBox(width: 54, child: Text('Point')),
              Expanded(child: Text('Latitude')),
              SizedBox(width: 12),
              Expanded(child: Text('Longitude')),
              SizedBox(width: 38),
            ],
          ),
        ),
        for (var i = 0; i < _longitudeControllers.length; i++)
          Container(
            key: ValueKey('coordinate-row-$i'),
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
            decoration: BoxDecoration(
              border: Border(
                bottom: BorderSide(
                  color: palette.outline.withValues(alpha: .55),
                ),
              ),
            ),
            child: Row(
              children: [
                SizedBox(
                  width: 54,
                  child: Text(
                    '${i + 1}',
                    style: TextStyle(
                      color: palette.technicalHighlight,
                      fontFamily: 'IBM Plex Mono',
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ),
                Expanded(
                  child: TextField(
                    key: ValueKey('latitude-$i'),
                    controller: _latitudeControllers[i],
                    onChanged: (_) => syncPreview(),
                    keyboardType: const TextInputType.numberWithOptions(
                      decimal: true,
                      signed: true,
                    ),
                    decoration: const InputDecoration(
                      isDense: true,
                      hintText: 'Latitude',
                      border: InputBorder.none,
                    ),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: TextField(
                    key: ValueKey('longitude-$i'),
                    controller: _longitudeControllers[i],
                    onChanged: (_) => syncPreview(),
                    keyboardType: const TextInputType.numberWithOptions(
                      decimal: true,
                      signed: true,
                    ),
                    decoration: const InputDecoration(
                      isDense: true,
                      hintText: 'Longitude',
                      border: InputBorder.none,
                    ),
                  ),
                ),
                SizedBox(
                  width: 38,
                  child: IconButton(
                    tooltip: 'Remove point',
                    onPressed: _longitudeControllers.length <= 3
                        ? null
                        : () {
                            setState(() {
                              _longitudeControllers.removeAt(i).dispose();
                              _latitudeControllers.removeAt(i).dispose();
                              syncPreview();
                            });
                          },
                    icon: const Icon(Icons.remove_circle_outline, size: 19),
                  ),
                ),
              ],
            ),
          ),
        Align(
          alignment: Alignment.centerLeft,
          child: TextButton.icon(
            onPressed: () {
              setState(() {
                _longitudeControllers.add(TextEditingController());
                _latitudeControllers.add(TextEditingController());
              });
            },
            icon: const Icon(Icons.add),
            label: const Text('Add point'),
          ),
        ),
      ],
    );
  }

  Widget _coordinatePreview(VinyasaPalette palette) {
    final points = <Offset>[];
    for (final line in _coordinatesController.text.split(RegExp(r'[\r\n]+'))) {
      final values = line.split(',');
      if (values.length == 2) {
        final longitude = double.tryParse(values[0].trim());
        final latitude = double.tryParse(values[1].trim());
        if (longitude != null && latitude != null) {
          points.add(Offset(longitude, latitude));
        }
      }
    }
    final validPoints = points.length >= 3;
    return Container(
      key: const ValueKey('coordinate-blueprint-preview'),
      margin: const EdgeInsets.fromLTRB(0, 20, 20, 20),
      decoration: BoxDecoration(
        color: palette.surface,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: palette.outline),
      ),
      clipBehavior: Clip.antiAlias,
      child: Stack(
        children: [
          Positioned.fill(
            child: CustomPaint(
              painter: _CoordinatePreviewPainter(
                points: points,
                line: palette.technicalHighlight,
              ),
            ),
          ),
          Positioned(
            right: 16,
            top: 16,
            child: Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: palette.elevatedSurface,
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: palette.outline),
              ),
              child: Text(
                'Points  ${points.length}',
                style: Theme.of(context).textTheme.labelLarge,
              ),
            ),
          ),
          Positioned(
            left: 16,
            bottom: 16,
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
              decoration: BoxDecoration(
                color: palette.elevatedSurface,
                border: Border.all(color: palette.outline),
              ),
              child: Text(
                '${points.length} points${validPoints ? '  •  boundary ready' : '  •  add at least 3'}',
                style: TextStyle(
                  color: palette.foreground,
                  fontFamily: 'IBM Plex Mono',
                  fontSize: 11,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    final scaffold = Scaffold(
      key: const ValueKey('vinyasa-manual-coordinates'),
      appBar: AppBar(title: const Text('Manual coordinates')),
      body: SafeArea(
        child: LayoutBuilder(
          builder: (context, constraints) {
            final desktop = constraints.maxWidth >= 900;
            final form = Form(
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
                      'Define site with coordinates',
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
                    Container(
                      decoration: BoxDecoration(
                        color: palette.surface,
                        border: Border.all(color: palette.outline),
                        borderRadius: BorderRadius.circular(12),
                      ),
                      child: _coordinateTable(palette),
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
                        DropdownMenuItem(
                          value: 'auto',
                          child: Text('Automatic'),
                        ),
                        DropdownMenuItem(
                          value: 'normal',
                          child: Text('Normal'),
                        ),
                        DropdownMenuItem(
                          value: 'rotated',
                          child: Text('Rotated'),
                        ),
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
                    PopupMenuButton<String>(
                      enabled: !_isSubmitting,
                      onSelected: (value) =>
                          setState(() => _planningArea = value),
                      itemBuilder: (context) => const [
                        PopupMenuItem(value: 'unknown', child: Text('Unknown')),
                        PopupMenuItem(
                          value: 'karnataka_outside_lpa',
                          child: Text('Karnataka outside declared LPA'),
                        ),
                        PopupMenuItem(
                          value: 'bengaluru_bda_declared_lpa',
                          child: Text('Bengaluru / BDA declared LPA'),
                        ),
                        PopupMenuItem(
                          value: 'other_declared_lpa',
                          child: Text('Other declared LPA'),
                        ),
                        PopupMenuItem(
                          value: 'india_central',
                          child: Text('India-wide central jurisdiction'),
                        ),
                      ],
                      child: Container(
                        height: 54,
                        padding: const EdgeInsets.symmetric(horizontal: 12),
                        alignment: Alignment.centerLeft,
                        decoration: BoxDecoration(
                          border: Border.all(color: palette.outline),
                          borderRadius: BorderRadius.circular(12),
                          color: palette.surface,
                        ),
                        child: Row(
                          children: [
                            Expanded(
                              child: Text(
                                'Planning area: $_planningArea',
                                overflow: TextOverflow.ellipsis,
                              ),
                            ),
                            const Icon(Icons.arrow_drop_down),
                          ],
                        ),
                      ),
                    ),
                    const SizedBox(height: 8),
                    Text(
                      'Rule sets are not legally enforced unless their source and applicability are verified.',
                      style: TextStyle(
                        color: palette.secondaryText,
                        fontSize: 12,
                      ),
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
                                child: CircularProgressIndicator(
                                  strokeWidth: 2,
                                ),
                              )
                            : const Icon(Icons.view_in_ar),
                        label: Text(
                          _isSubmitting ? 'Analyzing...' : 'Analyze land',
                          style: TextStyle(
                            fontSize: 16,
                            fontWeight: FontWeight.bold,
                          ),
                        ),
                        style: ElevatedButton.styleFrom(
                          backgroundColor: Theme.of(context)
                              .colorScheme
                              .primary,
                          foregroundColor: Theme.of(context)
                              .colorScheme
                              .onPrimary,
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
            );
            if (desktop)
              return Row(
                children: [
                  Expanded(flex: 55, child: form),
                  Expanded(flex: 45, child: _coordinatePreview(palette)),
                ],
              );
            return form;
          },
        ),
      ),
    );
    return VinyasaDesktopShell(
      activeLabel: 'Locate boundary',
      workflow: true,
      child: scaffold,
    );
  }
}

class _CoordinatePreviewPainter extends CustomPainter {
  const _CoordinatePreviewPainter({required this.points, required this.line});

  final List<Offset> points;
  final Color line;

  @override
  void paint(Canvas canvas, Size size) {
    canvas.drawRect(
      Offset.zero & size,
      Paint()..color = const Color(0xFF20282F),
    );
    if (points.isEmpty) return;
    final xs = points.map((point) => point.dx);
    final ys = points.map((point) => point.dy);
    final minX = xs.reduce(math.min);
    final maxX = xs.reduce(math.max);
    final minY = ys.reduce(math.min);
    final maxY = ys.reduce(math.max);

    Offset project(Offset point) {
      final width = (maxX - minX).abs() < 1e-9 ? 1 : maxX - minX;
      final height = (maxY - minY).abs() < 1e-9 ? 1 : maxY - minY;
      final scale = math.min(
        (size.width - 72) / width,
        (size.height - 72) / height,
      );
      final centerX = (minX + maxX) / 2;
      final centerY = (minY + maxY) / 2;
      return Offset(
        size.width / 2 + (point.dx - centerX) * scale,
        size.height / 2 - (point.dy - centerY) * scale,
      );
    }

    for (var i = 1; i < 5; i++) {
      final t = i / 5;
      final grid = Paint()
        ..color = line.withValues(alpha: .10)
        ..strokeWidth = 1;
      canvas.drawLine(
        Offset(30, size.height * t),
        Offset(size.width - 30, size.height * t),
        grid,
      );
      canvas.drawLine(
        Offset(size.width * t, 30),
        Offset(size.width * t, size.height - 30),
        grid,
      );
    }

    final path = Path()
      ..moveTo(project(points.first).dx, project(points.first).dy);
    for (final point in points.skip(1)) {
      final projected = project(point);
      path.lineTo(projected.dx, projected.dy);
    }
    path.close();
    canvas.drawPath(
      path,
      Paint()
        ..color = line.withValues(alpha: .18)
        ..style = PaintingStyle.fill,
    );
    canvas.drawPath(
      path,
      Paint()
        ..color = line
        ..strokeWidth = 2
        ..style = PaintingStyle.stroke,
    );
    for (var i = 0; i < points.length; i++) {
      final projected = project(points[i]);
      canvas.drawCircle(projected, 5, Paint()..color = line);
      final tp = TextPainter(
        text: TextSpan(
          text: '${i + 1}',
          style: const TextStyle(color: Colors.white, fontSize: 10),
        ),
        textDirection: TextDirection.ltr,
      )..layout();
      tp.paint(canvas, projected.translate(-tp.width / 2, -tp.height / 2));
    }
  }

  @override
  bool shouldRepaint(covariant _CoordinatePreviewPainter oldDelegate) =>
      oldDelegate.points != points || oldDelegate.line != line;
}

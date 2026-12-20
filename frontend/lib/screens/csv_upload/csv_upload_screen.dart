import 'dart:convert';
import 'dart:math';
import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';

import '../../core/network/land_api_service.dart';
import '../../core/theme/app_theme.dart';
import '../results/land_results_screen.dart';

class CsvUploadScreen extends StatefulWidget {
  const CsvUploadScreen({super.key});

  @override
  State<CsvUploadScreen> createState() => _CsvUploadScreenState();
}

class _CsvUploadScreenState extends State<CsvUploadScreen> {
  String? selectedFileName;
  String? validationMessage;

  List<Offset> points = [];

  bool isValid = false;
  bool isLoading = false;
  bool isGenerating = false;
  List<List<double>> boundaryCoordinates = [];

  String? generationError;
  final _nameController = TextEditingController(text: 'Survey Parcel');
  final _plotWidthController = TextEditingController(text: '10');
  final _plotLengthController = TextEditingController(text: '15');
  final _roadWidthController = TextEditingController(text: '4');
  final _setbackController = TextEditingController(text: '1');
  final _openSpaceController = TextEditingController(text: '10');
  final _plotCountController = TextEditingController();
  final _landTypeController = TextEditingController();
  String _orientation = 'auto';
  String _ruleSet = 'structural';
  String _planningArea = 'unknown';

  @override
  void dispose() {
    _nameController.dispose();
    _plotWidthController.dispose();
    _plotLengthController.dispose();
    _roadWidthController.dispose();
    _setbackController.dispose();
    _openSpaceController.dispose();
    _plotCountController.dispose();
    _landTypeController.dispose();
    super.dispose();
  }

  Future<void> _selectFile() async {
    try {
      final file = await FilePicker.pickFile(
        type: FileType.custom,
        allowedExtensions: ['csv'],
      );

      if (file == null) return;

      setState(() {
        isLoading = true;
        selectedFileName = file.name;
        points = [];
        boundaryCoordinates = [];
        validationMessage = null;
        isValid = false;
        generationError = null;
      });

      final bytes = await file.readAsBytes();
      final content = utf8.decode(bytes);

      if (!mounted) return;

      _validateCsv(content);
    } catch (e) {
      _showMessage('Could not open file: $e');
    } finally {
      if (mounted) {
        setState(() {
          isLoading = false;
        });
      }
    }
  }

  List<String> _parseCsvLine(String line) {
    final values = <String>[];
    final buffer = StringBuffer();

    bool insideQuotes = false;

    for (int i = 0; i < line.length; i++) {
      final char = line[i];

      if (char == '"') {
        if (insideQuotes && i + 1 < line.length && line[i + 1] == '"') {
          buffer.write('"');
          i++;
        } else {
          insideQuotes = !insideQuotes;
        }
      } else if (char == ',' && !insideQuotes) {
        values.add(buffer.toString());
        buffer.clear();
      } else {
        buffer.write(char);
      }
    }

    values.add(buffer.toString());
    return values;
  }

  void _validateCsv(String content) {
    final lines = const LineSplitter()
        .convert(content)
        .where((line) => line.trim().isNotEmpty)
        .toList();

    if (lines.isEmpty) {
      _setError('CSV must contain longitude and latitude coordinate rows.');
      return;
    }

    final firstRow = _parseCsvLine(lines.first.replaceFirst('\uFEFF', ''))
        .map((value) => value.trim().toLowerCase())
        .toList();
    final hasHeader =
        firstRow.length == 2 &&
        firstRow[0] == 'longitude' &&
        firstRow[1] == 'latitude';
    final startIndex = hasHeader ? 1 : 0;
    final parsedPoints = <Offset>[];
    final parsedCoordinates = <List<double>>[];

    for (int i = startIndex; i < lines.length; i++) {
      final values = _parseCsvLine(lines[i]);

      if (values.length != 2) {
        _setError('CSV row ${i + 1} must contain longitude and latitude.');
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
        _setError(
          'Row ${i + 1} must contain valid EPSG:4326 longitude and latitude.',
        );
        return;
      }

      parsedPoints.add(Offset(longitude, latitude));
      parsedCoordinates.add([longitude, latitude]);
    }

    if (parsedPoints.length < 3) {
      _setError('At least three boundary points are required.');
      return;
    }

    if (parsedCoordinates.first[0] != parsedCoordinates.last[0] ||
        parsedCoordinates.first[1] != parsedCoordinates.last[1]) {
      parsedCoordinates.add(List<double>.from(parsedCoordinates.first));
    }

    setState(() {
      points = parsedPoints;
      boundaryCoordinates = parsedCoordinates;
      isValid = true;

      validationMessage = 'Coordinate rows parsed. The backend will validate the boundary and generate measurements.';
    });
  }

  void _setError(String message) {
    setState(() {
      points = [];
      boundaryCoordinates = [];
      isValid = false;
      validationMessage = message;
    });
  }

  Future<void> _generateFromSurvey() async {
    final requirementsValues = [
      _plotWidthController,
      _plotLengthController,
      _roadWidthController,
      _setbackController,
      _openSpaceController,
    ].map((controller) => double.tryParse(controller.text.trim())).toList();
    if (requirementsValues.any((value) => value == null || !value.isFinite)) {
      setState(
        () => generationError = 'Enter valid numeric planning requirements.',
      );
      return;
    }
    if (requirementsValues[0]! <= 0 ||
        requirementsValues[1]! <= 0 ||
        requirementsValues[2]! <= 0 ||
        requirementsValues[3]! < 0 ||
        requirementsValues[4]! < 0 ||
        requirementsValues[4]! > 100) {
      setState(() {
        generationError = 'Plot and road dimensions must be positive; setback must be non-negative and open space between 0 and 100%.';
      });
      return;
    }
    final requestedPlotCount = int.tryParse(_plotCountController.text.trim());
    if (_plotCountController.text.trim().isNotEmpty &&
        (requestedPlotCount == null || requestedPlotCount < 1)) {
      setState(
        () => generationError =
            'Requested plot count must be a positive whole number.',
      );
      return;
    }
    final requirements = LandPlanningRequirements(
      plotWidth: requirementsValues[0]!,
      plotLength: requirementsValues[1]!,
      roadWidth: requirementsValues[2]!,
      setbackDistance: requirementsValues[3]!,
      openSpacePercentage: requirementsValues[4]!,
      preferredOrientation: _orientation,
      requestedPlotCount: requestedPlotCount,
      landType: _landTypeController.text.trim(),
      governmentRuleSet: _ruleSet,
      planningArea: _planningArea,
    );
    final csv = StringBuffer('longitude,latitude\n');
    for (final coordinate in boundaryCoordinates) {
      csv.writeln('${coordinate[0]},${coordinate[1]}');
    }
    setState(() {
      isGenerating = true;
      generationError = null;
    });
    try {
      final result = await LandApiService.instance.createLandFromCsv(
        filename: selectedFileName ?? 'survey.csv',
        bytes: Uint8List.fromList(utf8.encode(csv.toString())),
        name: _nameController.text.trim().isEmpty
            ? 'Survey Parcel'
            : _nameController.text.trim(),
        requirements: requirements,
      );
      if (!mounted) return;
      await Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => LandResultsScreen(
            result: result,
            coordinates: boundaryCoordinates,
            requirements: requirements,
          ),
        ),
      );
    } on LandApiException catch (error) {
      if (mounted) setState(() => generationError = error.message);
    } catch (error) {
      if (mounted) {
        setState(
          () => generationError = 'Could not generate the layout: $error',
        );
      }
    } finally {
      if (mounted) setState(() => isGenerating = false);
    }
  }

  void _showMessage(String message) {
    if (!mounted) return;

    ScaffoldMessenger.of(context)
        .showSnackBar(SnackBar(content: Text(message)));
  }

  Widget _planningField(
    String label,
    TextEditingController controller, {
    TextInputType? keyboardType,
  }) {
    return TextField(
      controller: controller,
      enabled: !isGenerating,
      keyboardType:
          keyboardType ??
          const TextInputType.numberWithOptions(decimal: true),
      decoration: InputDecoration(labelText: label, isDense: true),
    );
  }

  Widget _buildInfoCard({
    required IconData icon,
    required String title,
    required String description,
  }) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppTheme.surfaceColor,
        borderRadius: BorderRadius.circular(14),
      ),
      child: Row(
        children: [
          Icon(icon, color: AppTheme.primaryColor, size: 26),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  title,
                  style: const TextStyle(
                    color: AppTheme.textColor,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                const SizedBox(height: 5),
                Text(
                  description,
                  style: const TextStyle(
                    color: AppTheme.secondaryColor,
                    fontSize: 12,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildCoordinatePreview() {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppTheme.surfaceColor,
        borderRadius: BorderRadius.circular(14),
      ),
      child: Column(
        children: [
          const Row(
            children: [
              Expanded(
                child: Text(
                  'Point',
                  style: TextStyle(
                    color: AppTheme.primaryColor,
                    fontWeight: FontWeight.bold,
                  ),
                ),
              ),
              Expanded(
                child: Text(
                  'Longitude',
                  style: TextStyle(
                    color: AppTheme.primaryColor,
                    fontWeight: FontWeight.bold,
                  ),
                ),
              ),
              Expanded(
                child: Text(
                  'Latitude',
                  style: TextStyle(
                    color: AppTheme.primaryColor,
                    fontWeight: FontWeight.bold,
                  ),
                ),
              ),
            ],
          ),
          const Divider(),
          ...points.asMap().entries.map(
            (entry) => Padding(
              padding: const EdgeInsets.symmetric(vertical: 7),
              child: Row(
                children: [
                  Expanded(
                    child: Text(
                      '${entry.key + 1}',
                      style: const TextStyle(color: AppTheme.textColor),
                    ),
                  ),
                  Expanded(
                    child: Text(
                      entry.value.dx.toString(),
                      style: const TextStyle(color: AppTheme.textColor),
                    ),
                  ),
                  Expanded(
                    child: Text(
                      entry.value.dy.toString(),
                      style: const TextStyle(color: AppTheme.textColor),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildBoundaryVisualization() {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: AppTheme.surfaceColor,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppTheme.primaryColor.withValues(alpha: 0.3)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Row(
            children: [
              Icon(Icons.grid_on_rounded, color: AppTheme.primaryColor),
              SizedBox(width: 9),
              Text(
                '2D Land Boundary',
                style: TextStyle(
                  color: AppTheme.textColor,
                  fontWeight: FontWeight.bold,
                  fontSize: 16,
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          const Text(
            'Automatically generated from uploaded coordinates',
            style: TextStyle(color: AppTheme.secondaryColor, fontSize: 11),
          ),
          const SizedBox(height: 14),
          SizedBox(
            height: 260,
            width: double.infinity,
            child: CustomPaint(painter: _BoundaryPainter(points: points)),
          ),
          const SizedBox(height: 10),
          const Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Icon(Icons.circle, color: AppTheme.primaryColor, size: 10),
              SizedBox(width: 6),
              Text(
                'Boundary points',
                style: TextStyle(color: AppTheme.secondaryColor, fontSize: 11),
              ),
              SizedBox(width: 18),
              Icon(Icons.crop_square, color: AppTheme.primaryColor, size: 14),
              SizedBox(width: 6),
              Text(
                'Land boundary',
                style: TextStyle(color: AppTheme.secondaryColor, fontSize: 11),
              ),
            ],
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Survey CSV Upload')),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(20),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text(
                'Upload Survey Data',
                style: TextStyle(
                  color: AppTheme.textColor,
                  fontSize: 25,
                  fontWeight: FontWeight.bold,
                ),
              ),
              const SizedBox(height: 8),
              const Text(
                'Import your land survey coordinates using a CSV file.',
                style: TextStyle(
                  color: AppTheme.secondaryColor,
                  fontSize: 14,
                  height: 1.5,
                ),
              ),
              const SizedBox(height: 28),

              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(26),
                decoration: BoxDecoration(
                  color: AppTheme.surfaceColor,
                  borderRadius: BorderRadius.circular(18),
                  border: Border.all(
                    color: AppTheme.primaryColor.withValues(alpha: 0.5),
                    width: 1.5,
                  ),
                ),
                child: Column(
                  children: [
                    const Icon(
                      Icons.cloud_upload_outlined,
                      size: 65,
                      color: AppTheme.primaryColor,
                    ),
                    const SizedBox(height: 18),
                    const Text(
                      'Choose Your Survey File',
                      style: TextStyle(
                        color: AppTheme.textColor,
                        fontSize: 18,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    const SizedBox(height: 8),
                    const Text(
                      'Select a CSV file containing your land boundary coordinates.',
                      textAlign: TextAlign.center,
                      style: TextStyle(
                        color: AppTheme.secondaryColor,
                        fontSize: 13,
                        height: 1.5,
                      ),
                    ),
                    const SizedBox(height: 22),
                    ElevatedButton.icon(
                      onPressed: isLoading ? null : _selectFile,
                      icon: const Icon(Icons.folder_open_rounded),
                      label: Text(
                        isLoading ? 'Reading File...' : 'Browse Files',
                      ),
                      style: ElevatedButton.styleFrom(
                        backgroundColor: AppTheme.primaryColor,
                        foregroundColor: Colors.white,
                        padding: const EdgeInsets.symmetric(
                          horizontal: 24,
                          vertical: 14,
                        ),
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(12),
                        ),
                      ),
                    ),
                    const SizedBox(height: 14),
                    const Text(
                      'Supported format: .csv',
                      style: TextStyle(
                        color: AppTheme.secondaryColor,
                        fontSize: 12,
                      ),
                    ),
                  ],
                ),
              ),

              const SizedBox(height: 24),

              if (selectedFileName != null) ...[
                Container(
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(
                    color: AppTheme.surfaceColor,
                    borderRadius: BorderRadius.circular(14),
                  ),
                  child: Row(
                    children: [
                      const Icon(
                        Icons.description_outlined,
                        color: AppTheme.primaryColor,
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Text(
                          selectedFileName!,
                          style: const TextStyle(color: AppTheme.textColor),
                        ),
                      ),
                      Icon(
                        isValid ? Icons.check_circle : Icons.info_outline,
                        color: isValid
                            ? AppTheme.primaryColor
                            : AppTheme.secondaryColor,
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 14),
              ],

              if (validationMessage != null) ...[
                Container(
                  width: double.infinity,
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(
                    color: AppTheme.surfaceColor,
                    borderRadius: BorderRadius.circular(14),
                    border: Border.all(
                      color: isValid
                          ? AppTheme.primaryColor
                          : AppTheme.errorColor,
                    ),
                  ),
                  child: Text(
                    validationMessage!,
                    style: TextStyle(
                      color: isValid
                          ? AppTheme.primaryColor
                          : AppTheme.errorColor,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ),
                const SizedBox(height: 20),
              ],

              if (isValid) ...[
                const Text(
                  'Subdivision requirements',
                  style: TextStyle(
                    color: AppTheme.textColor,
                    fontSize: 19,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                const SizedBox(height: 10),
                _planningField('Project name', _nameController),
                const SizedBox(height: 10),
                Row(
                  children: [
                    Expanded(
                      child: _planningField(
                        'Plot width (m)',
                        _plotWidthController,
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: _planningField(
                        'Plot length (m)',
                        _plotLengthController,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                Row(
                  children: [
                    Expanded(
                      child: _planningField(
                        'Road width (m)',
                        _roadWidthController,
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: _planningField('Setback (m)', _setbackController),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                Row(
                  children: [
                    Expanded(
                      child: _planningField(
                        'Open space (%)',
                        _openSpaceController,
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: DropdownButtonFormField<String>(
                        value: _orientation,
                        decoration: const InputDecoration(
                          labelText: 'Orientation',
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
                        onChanged: isGenerating
                            ? null
                            : (value) {
                                if (value != null) {
                                  setState(() => _orientation = value);
                                }
                              },
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                Row(
                  children: [
                    Expanded(
                      child: _planningField(
                        'Requested plot count (optional)',
                        _plotCountController,
                        keyboardType: TextInputType.number,
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: _planningField(
                        'Land type (optional)',
                        _landTypeController,
                        keyboardType: TextInputType.text,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                DropdownButtonFormField<String>(
                  value: _ruleSet,
                  decoration: const InputDecoration(
                    labelText: 'Government rule set',
                  ),
                  items: const [
                    DropdownMenuItem(
                      value: 'structural',
                      child: Text('Structural checks only'),
                    ),
                    DropdownMenuItem(
                      value: 'karnataka_2025_outside_lpa',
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
                      child: Text('India-wide central guidance'),
                    ),
                  ],
                  onChanged: isGenerating
                      ? null
                      : (value) {
                          if (value != null) {
                            setState(() => _ruleSet = value);
                          }
                        },
                ),
                const SizedBox(height: 10),
                DropdownButtonFormField<String>(
                  value: _planningArea,
                  decoration: const InputDecoration(labelText: 'Planning area'),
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
                  onChanged: isGenerating
                      ? null
                      : (value) {
                          if (value != null) {
                            setState(() => _planningArea = value);
                          }
                        },
                ),
                const Padding(
                  padding: EdgeInsets.only(top: 8),
                  child: Text(
                    'Rule sets without verified source documents are not enforced as legal requirements.',
                    style: TextStyle(color: Colors.white60, fontSize: 11),
                  ),
                ),
                const SizedBox(height: 12),
                if (generationError != null) ...[
                  Container(
                    width: double.infinity,
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: AppTheme.errorColor.withValues(alpha: 0.12),
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: Text(
                      generationError!,
                      style: const TextStyle(color: AppTheme.errorColor),
                    ),
                  ),
                  const SizedBox(height: 10),
                ],
                SizedBox(
                  width: double.infinity,
                  child: ElevatedButton.icon(
                    onPressed: isGenerating ? null : _generateFromSurvey,
                    icon: isGenerating
                        ? const SizedBox.square(
                            dimension: 18,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          )
                        : const Icon(Icons.view_in_ar),
                    label: Text(
                      isGenerating ? 'Generating...' : 'Generate Layout',
                    ),
                  ),
                ),
                const SizedBox(height: 12),
                _buildInfoCard(
                  icon: Icons.location_on_outlined,
                  title: 'Boundary points',
                  description:
                      '${points.length} coordinates parsed; backend measurements appear with generated results.',
                ),
                const SizedBox(height: 24),
                _buildBoundaryVisualization(),
                const SizedBox(height: 24),
                const Text(
                  'Coordinate Preview',
                  style: TextStyle(
                    color: AppTheme.textColor,
                    fontSize: 19,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                const SizedBox(height: 12),
                _buildCoordinatePreview(),
                const SizedBox(height: 24),
              ],

              const Text(
                'CSV File Requirements',
                style: TextStyle(
                  color: AppTheme.textColor,
                  fontSize: 19,
                  fontWeight: FontWeight.bold,
                ),
              ),
              const SizedBox(height: 15),

              _buildInfoCard(
                icon: Icons.table_chart_rounded,
                title: 'Coordinate columns',
                description: 'Use longitude,latitude in EPSG:4326 order. Optional header: longitude,latitude.',
              ),
              const SizedBox(height: 12),

              _buildInfoCard(
                icon: Icons.format_list_numbered_rounded,
                title: 'Boundary Points',
                description: 'Include at least three corners; the closing coordinate is added automatically.',
              ),
              const SizedBox(height: 12),

              _buildInfoCard(
                icon: Icons.file_present_rounded,
                title: 'CSV Format',
                description: 'Upload a valid comma-separated values file.',
              ),
            ],
          ),
        ),
      ),
    );
  }
}

// Draws the land polygon from the uploaded coordinates.
class _BoundaryPainter extends CustomPainter {
  final List<Offset> points;

  _BoundaryPainter({required this.points});

  @override
  void paint(Canvas canvas, Size size) {
    if (points.length < 3) return;

    const padding = 38.0;

    final gridPaint = Paint()
      ..color = Colors.white.withValues(alpha: 0.07)
      ..strokeWidth = 1;

    // Draw background grid.
    for (int i = 0; i <= 5; i++) {
      final x = padding + (size.width - padding * 2) * i / 5;

      final y = padding + (size.height - padding * 2) * i / 5;

      canvas.drawLine(
        Offset(x, padding),
        Offset(x, size.height - padding),
        gridPaint,
      );

      canvas.drawLine(
        Offset(padding, y),
        Offset(size.width - padding, y),
        gridPaint,
      );
    }

    final minX = points.map((p) => p.dx).reduce(min);
    final maxX = points.map((p) => p.dx).reduce(max);
    final minY = points.map((p) => p.dy).reduce(min);
    final maxY = points.map((p) => p.dy).reduce(max);

    final availableWidth = size.width - padding * 2;
    final availableHeight = size.height - padding * 2;

    final rangeX = maxX - minX;
    final rangeY = maxY - minY;

    final scaleX = rangeX == 0 ? 1.0 : availableWidth / rangeX;
    final scaleY = rangeY == 0 ? 1.0 : availableHeight / rangeY;

    final scale = min(scaleX, scaleY);

    final drawingWidth = rangeX * scale;
    final drawingHeight = rangeY * scale;

    final left = (size.width - drawingWidth) / 2;
    final top = (size.height - drawingHeight) / 2;

    final screenPoints = points.map((point) {
      return Offset(
        left + (point.dx - minX) * scale,
        top + (maxY - point.dy) * scale,
      );
    }).toList();

    // Create closed polygon path.
    final path = Path()..moveTo(screenPoints.first.dx, screenPoints.first.dy);

    for (int i = 1; i < screenPoints.length; i++) {
      path.lineTo(screenPoints[i].dx, screenPoints[i].dy);
    }

    path.close();

    // Fill the land parcel.
    final fillPaint = Paint()
      ..color = AppTheme.primaryColor.withValues(alpha: 0.18)
      ..style = PaintingStyle.fill;

    canvas.drawPath(path, fillPaint);

    // Draw polygon boundary.
    final boundaryPaint = Paint()
      ..color = AppTheme.primaryColor
      ..strokeWidth = 3
      ..style = PaintingStyle.stroke
      ..strokeJoin = StrokeJoin.round;

    canvas.drawPath(path, boundaryPaint);

    // Draw boundary points and their labels.
    final pointPaint = Paint()
      ..color = AppTheme.primaryColor
      ..style = PaintingStyle.fill;

    final borderPaint = Paint()
      ..color = Colors.white
      ..strokeWidth = 2
      ..style = PaintingStyle.stroke;

    for (int i = 0; i < screenPoints.length; i++) {
      final point = screenPoints[i];

      canvas.drawCircle(point, 6, pointPaint);
      canvas.drawCircle(point, 6, borderPaint);

      final textPainter = TextPainter(
        text: TextSpan(
          text: 'P${i + 1}',
          style: const TextStyle(
            color: Colors.white,
            fontSize: 11,
            fontWeight: FontWeight.bold,
          ),
        ),
        textDirection: TextDirection.ltr,
      );

      textPainter.layout();

      textPainter.paint(canvas, Offset(point.dx + 9, point.dy - 19));
    }

    // Show X and Y axis labels.
    final axisPainter = TextPainter(
      text: const TextSpan(
        text: 'X  →',
        style: TextStyle(color: AppTheme.secondaryColor, fontSize: 11),
      ),
      textDirection: TextDirection.ltr,
    );

    axisPainter.layout();
    axisPainter.paint(canvas, Offset(size.width - 40, size.height - 20));

    final yPainter = TextPainter(
      text: const TextSpan(
        text: 'Y ↑',
        style: TextStyle(color: AppTheme.secondaryColor, fontSize: 11),
      ),
      textDirection: TextDirection.ltr,
    );

    yPainter.layout();
    yPainter.paint(canvas, const Offset(4, 8));
  }

  @override
  bool shouldRepaint(covariant _BoundaryPainter oldDelegate) {
    return oldDelegate.points != points;
  }
}


import 'dart:convert';
import 'dart:math';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';

class CsvUploadScreen extends StatefulWidget {
  const CsvUploadScreen({super.key});

  @override
  State<CsvUploadScreen> createState() => _CsvUploadScreenState();
}

class _CsvUploadScreenState extends State<CsvUploadScreen> {
  String? selectedFileName;
  String? validationMessage;

  List<Offset> points = [];
  List<String> validationChecks = [];

  bool isValid = false;
  bool isLoading = false;

  double landArea = 0;
  double perimeter = 0;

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
        validationChecks = [];
        validationMessage = null;
        isValid = false;
        landArea = 0;
        perimeter = 0;
      });

      final bytes = await file.readAsBytes();
      final content = utf8.decode(
        bytes,
        allowMalformed: true,
      );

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
        if (insideQuotes &&
            i + 1 < line.length &&
            line[i + 1] == '"') {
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

  static const double _geometryEpsilon = 1e-9;

  bool _samePoint(Offset a, Offset b) {
    return (a.dx - b.dx).abs() <= _geometryEpsilon &&
        (a.dy - b.dy).abs() <= _geometryEpsilon;
  }

  double _orientation(Offset a, Offset b, Offset c) {
    return (b.dx - a.dx) * (c.dy - a.dy) -
        (b.dy - a.dy) * (c.dx - a.dx);
  }

  bool _onSegment(Offset a, Offset b, Offset p) {
    return p.dx >= min(a.dx, b.dx) - _geometryEpsilon &&
        p.dx <= max(a.dx, b.dx) + _geometryEpsilon &&
        p.dy >= min(a.dy, b.dy) - _geometryEpsilon &&
        p.dy <= max(a.dy, b.dy) + _geometryEpsilon;
  }

  bool _segmentsIntersect(Offset a, Offset b, Offset c, Offset d) {
    final o1 = _orientation(a, b, c);
    final o2 = _orientation(a, b, d);
    final o3 = _orientation(c, d, a);
    final o4 = _orientation(c, d, b);

    final properIntersection =
        ((o1 > _geometryEpsilon && o2 < -_geometryEpsilon) ||
            (o1 < -_geometryEpsilon && o2 > _geometryEpsilon)) &&
        ((o3 > _geometryEpsilon && o4 < -_geometryEpsilon) ||
            (o3 < -_geometryEpsilon && o4 > _geometryEpsilon));

    if (properIntersection) return true;

    if (o1.abs() <= _geometryEpsilon && _onSegment(a, b, c)) return true;
    if (o2.abs() <= _geometryEpsilon && _onSegment(a, b, d)) return true;
    if (o3.abs() <= _geometryEpsilon && _onSegment(c, d, a)) return true;
    if (o4.abs() <= _geometryEpsilon && _onSegment(c, d, b)) return true;

    return false;
  }

  String? _findDuplicatePoint(List<Offset> boundary) {
    for (int i = 0; i < boundary.length; i++) {
      for (int j = i + 1; j < boundary.length; j++) {
        if (_samePoint(boundary[i], boundary[j])) {
          return 'Duplicate coordinates found at points ${i + 1} and ${j + 1}.';
        }
      }
    }
    return null;
  }

  String? _findSelfIntersection(List<Offset> boundary) {
    final count = boundary.length;
    for (int i = 0; i < count; i++) {
      final a = boundary[i];
      final b = boundary[(i + 1) % count];
      for (int j = i + 1; j < count; j++) {
        // Adjacent edges share a legitimate endpoint.
        if (j == i || j == i + 1 || (i == 0 && j == count - 1)) {
          continue;
        }
        final c = boundary[j];
        final d = boundary[(j + 1) % count];
        if (_segmentsIntersect(a, b, c, d)) {
          return 'Boundary edges ${i + 1} and ${j + 1} intersect.';
        }
      }
    }
    return null;
  }

  void _validateCsv(String content) {
    final lines = const LineSplitter()
        .convert(content)
        .where((line) => line.trim().isNotEmpty)
        .toList();

    if (lines.length < 2) {
      _setError('CSV must contain a header and coordinate rows.');
      return;
    }

    final headers = _parseCsvLine(lines.first)
        .map((value) => value.trim().toLowerCase())
        .toList();

    final xIndex = headers.indexWhere(
      (value) => ['x', 'easting'].contains(value),
    );
    final yIndex = headers.indexWhere(
      (value) => ['y', 'northing'].contains(value),
    );

    if (xIndex == -1 || yIndex == -1) {
      _setError('Missing X and Y coordinate columns.');
      return;
    }

    final parsedPoints = <Offset>[];

    for (int i = 1; i < lines.length; i++) {
      final values = _parseCsvLine(lines[i]);
      if (values.length <= xIndex || values.length <= yIndex) {
        _setError('Invalid CSV structure at row ${i + 1}.');
        return;
      }

      final x = double.tryParse(values[xIndex].trim());
      final y = double.tryParse(values[yIndex].trim());
      if (x == null || y == null || !x.isFinite || !y.isFinite) {
        _setError('Invalid coordinate at row ${i + 1}.');
        return;
      }
      parsedPoints.add(Offset(x, y));
    }

    // A repeated first point at the end is a common way to close a CSV polygon.
    if (parsedPoints.length > 3 &&
        _samePoint(parsedPoints.first, parsedPoints.last)) {
      parsedPoints.removeLast();
    }

    if (parsedPoints.length < 3) {
      _setError('At least three boundary points are required.');
      return;
    }

    final duplicateError = _findDuplicatePoint(parsedPoints);
    if (duplicateError != null) {
      _setError(duplicateError);
      return;
    }

    final intersectionError = _findSelfIntersection(parsedPoints);
    if (intersectionError != null) {
      _setError('Invalid boundary: $intersectionError');
      return;
    }

    // Shoelace formula for polygon area.
    double area = 0;
    for (int i = 0; i < parsedPoints.length; i++) {
      final current = parsedPoints[i];
      final next = parsedPoints[(i + 1) % parsedPoints.length];
      area += current.dx * next.dy - next.dx * current.dy;
    }
    area = area.abs() / 2;

    if (area <= _geometryEpsilon) {
      _setError('The boundary points do not form a valid area.');
      return;
    }

    // Calculate polygon perimeter.
    double totalPerimeter = 0;
    for (int i = 0; i < parsedPoints.length; i++) {
      final current = parsedPoints[i];
      final next = parsedPoints[(i + 1) % parsedPoints.length];
      final dx = next.dx - current.dx;
      final dy = next.dy - current.dy;
      totalPerimeter += sqrt(dx * dx + dy * dy);
    }

    setState(() {
      points = parsedPoints;
      landArea = area;
      perimeter = totalPerimeter;
      isValid = true;
      validationChecks = [
        'Coordinate columns detected',
        'At least 3 boundary points found',
        'No duplicate coordinates',
        'No self-intersecting edges',
        'Valid polygon area calculated',
      ];
      validationMessage =
          'CSV validated successfully! ${parsedPoints.length} boundary points found.';
    });
  }

  void _setError(String message) {
    setState(() {
      points = [];
      validationChecks = [];
      isValid = false;
      landArea = 0;
      perimeter = 0;
      validationMessage = message;
    });
  }

  void _showMessage(String message) {
    if (!mounted) return;

    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(message)),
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
          Icon(
            icon,
            color: AppTheme.primaryColor,
            size: 26,
          ),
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

  Widget _buildResultCard({
    required IconData icon,
    required String title,
    required String value,
    required String unit,
  }) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          color: AppTheme.surfaceColor,
          borderRadius: BorderRadius.circular(14),
          border: Border.all(
            color: AppTheme.primaryColor.withValues(alpha: 0.35),
          ),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(
              icon,
              color: AppTheme.primaryColor,
              size: 25,
            ),
            const SizedBox(height: 12),
            Text(
              title,
              style: const TextStyle(
                color: AppTheme.secondaryColor,
                fontSize: 12,
              ),
            ),
            const SizedBox(height: 7),
            Text(
              value,
              style: const TextStyle(
                color: AppTheme.textColor,
                fontSize: 20,
                fontWeight: FontWeight.bold,
              ),
            ),
            Text(
              unit,
              style: const TextStyle(
                color: AppTheme.secondaryColor,
                fontSize: 11,
              ),
            ),
          ],
        ),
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
                  'X',
                  style: TextStyle(
                    color: AppTheme.primaryColor,
                    fontWeight: FontWeight.bold,
                  ),
                ),
              ),
              Expanded(
                child: Text(
                  'Y',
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
                      style: const TextStyle(
                        color: AppTheme.textColor,
                      ),
                    ),
                  ),
                  Expanded(
                    child: Text(
                      entry.value.dx.toString(),
                      style: const TextStyle(
                        color: AppTheme.textColor,
                      ),
                    ),
                  ),
                  Expanded(
                    child: Text(
                      entry.value.dy.toString(),
                      style: const TextStyle(
                        color: AppTheme.textColor,
                      ),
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
        border: Border.all(
          color: AppTheme.primaryColor.withValues(alpha: 0.3),
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Row(
            children: [
              Icon(
                Icons.grid_on_rounded,
                color: AppTheme.primaryColor,
              ),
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
            style: TextStyle(
              color: AppTheme.secondaryColor,
              fontSize: 11,
            ),
          ),
          const SizedBox(height: 14),
          SizedBox(
            height: 260,
            width: double.infinity,
            child: CustomPaint(
              painter: _BoundaryPainter(points: points),
            ),
          ),
          const SizedBox(height: 10),
          const Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Icon(
                Icons.circle,
                color: AppTheme.primaryColor,
                size: 10,
              ),
              SizedBox(width: 6),
              Text(
                'Boundary points',
                style: TextStyle(
                  color: AppTheme.secondaryColor,
                  fontSize: 11,
                ),
              ),
              SizedBox(width: 18),
              Icon(
                Icons.crop_square,
                color: AppTheme.primaryColor,
                size: 14,
              ),
              SizedBox(width: 6),
              Text(
                'Land boundary',
                style: TextStyle(
                  color: AppTheme.secondaryColor,
                  fontSize: 11,
                ),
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
      appBar: AppBar(
        title: const Text('Survey CSV Upload'),
      ),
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
                          style: const TextStyle(
                            color: AppTheme.textColor,
                          ),
                        ),
                      ),
                      Icon(
                        isValid
                            ? Icons.check_circle
                            : Icons.info_outline,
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

              if (isValid && validationChecks.isNotEmpty) ...[
                Container(
                  width: double.infinity,
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(
                    color: AppTheme.surfaceColor,
                    borderRadius: BorderRadius.circular(14),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text(
                        'Boundary Validation',
                        style: TextStyle(
                          color: AppTheme.textColor,
                          fontWeight: FontWeight.bold,
                          fontSize: 16,
                        ),
                      ),
                      const SizedBox(height: 12),
                      ...validationChecks.map(
                        (check) => Padding(
                          padding: const EdgeInsets.symmetric(vertical: 5),
                          child: Row(
                            children: [
                              const Icon(
                                Icons.check_circle,
                                color: AppTheme.primaryColor,
                                size: 18,
                              ),
                              const SizedBox(width: 10),
                              Expanded(
                                child: Text(
                                  check,
                                  style: const TextStyle(
                                    color: AppTheme.textColor,
                                    fontSize: 13,
                                  ),
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 20),
              ],

              if (isValid) ...[
                const Text(
                  'Land Measurements',
                  style: TextStyle(
                    color: AppTheme.textColor,
                    fontSize: 19,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    _buildResultCard(
                      icon: Icons.square_foot_rounded,
                      title: 'Land Area',
                      value: landArea.toStringAsFixed(2),
                      unit: 'square metres (m²)',
                    ),
                    const SizedBox(width: 12),
                    _buildResultCard(
                      icon: Icons.straighten_rounded,
                      title: 'Perimeter',
                      value: perimeter.toStringAsFixed(2),
                      unit: 'metres (m)',
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                _buildInfoCard(
                  icon: Icons.location_on_outlined,
                  title: 'Boundary Points',
                  description: '${points.length} points detected',
                ),
                const SizedBox(height: 24),

                // NEW: 2D boundary visualization.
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
                title: 'Coordinate Columns',
                description: 'Include X and Y coordinate columns.',
              ),
              const SizedBox(height: 12),

              _buildInfoCard(
                icon: Icons.format_list_numbered_rounded,
                title: 'Boundary Points',
                description: 'Include at least three boundary points.',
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
      final x = padding +
          (size.width - padding * 2) * i / 5;

      final y = padding +
          (size.height - padding * 2) * i / 5;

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
    final path = Path()
      ..moveTo(screenPoints.first.dx, screenPoints.first.dy);

    for (int i = 1; i < screenPoints.length; i++) {
      path.lineTo(
        screenPoints[i].dx,
        screenPoints[i].dy,
      );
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

      textPainter.paint(
        canvas,
        Offset(
          point.dx + 9,
          point.dy - 19,
        ),
      );
    }

    // Show X and Y axis labels.
    final axisPainter = TextPainter(
      text: const TextSpan(
        text: 'X  →',
        style: TextStyle(
          color: AppTheme.secondaryColor,
          fontSize: 11,
        ),
      ),
      textDirection: TextDirection.ltr,
    );

    axisPainter.layout();
    axisPainter.paint(
      canvas,
      Offset(size.width - 40, size.height - 20),
    );

    final yPainter = TextPainter(
      text: const TextSpan(
        text: 'Y ↑',
        style: TextStyle(
          color: AppTheme.secondaryColor,
          fontSize: 11,
        ),
      ),
      textDirection: TextDirection.ltr,
    );

    yPainter.layout();
    yPainter.paint(
      canvas,
      const Offset(4, 8),
    );
  }

  @override
  bool shouldRepaint(covariant _BoundaryPainter oldDelegate) {
    return oldDelegate.points != points;
  }
}

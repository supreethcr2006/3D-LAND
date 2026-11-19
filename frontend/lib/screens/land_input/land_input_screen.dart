import 'package:flutter/material.dart';
import '../../core/theme/app_theme.dart';

class LandInputScreen extends StatefulWidget {
  const LandInputScreen({super.key});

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
  final _openSpaceController = TextEditingController(text: '10');
  final _targetPlotsController = TextEditingController();
  String _targetPlotsValue = '';

  @override
  void initState() {
    super.initState();

    _lengthController.addListener(_updateCalculations);
    _widthController.addListener(_updateCalculations);
    _plotLengthController.addListener(_updateCalculations);
    _plotWidthController.addListener(_updateCalculations);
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
    _openSpaceController.dispose();
    _targetPlotsController.dispose();

    super.dispose();
  }

  void _updateCalculations() {
    if (mounted) {
      setState(() {});
    }
  }

  double? _getValue(TextEditingController controller) {
    return double.tryParse(controller.text.trim());
  }

  double? get _estimatedLandArea {
    final length = _getValue(_lengthController);
    final width = _getValue(_widthController);

    if (length == null || width == null || length <= 0 || width <= 0) {
      return null;
    }

    return length * width;
  }

  double? get _plotArea {
    final length = _getValue(_plotLengthController);
    final width = _getValue(_plotWidthController);

    if (length == null || width == null || length <= 0 || width <= 0) {
      return null;
    }

    return length * width;
  }

  double? get _enteredLandArea => _getValue(_areaController);

  double? get _openSpacePercentage => _getValue(_openSpaceController);

  double? get _roadWidth => _getValue(_roadWidthController);

  String _formatArea(double value) {
    return value.toStringAsFixed(2);
  }

  String? _validatePositiveNumber(String? value) {
    if (value == null || value.trim().isEmpty) {
      return 'This field is required';
    }

    final number = double.tryParse(value.trim());

    if (number == null) {
      return 'Enter a valid number';
    }

    if (number <= 0) {
      return 'Value must be greater than zero';
    }

    return null;
  }

  String? _validateOptionalPositiveNumber(String? value) {
    if (value == null || value.trim().isEmpty) {
      return null;
    }

    final number = double.tryParse(value.trim());

    if (number == null) {
      return 'Enter a valid number';
    }

    if (number <= 0) {
      return 'Value must be greater than zero';
    }

    return null;
  }

  String? _validateOpenSpace(String? value) {
    if (value == null || value.trim().isEmpty) {
      return 'Enter open space percentage';
    }

    final number = double.tryParse(value.trim());

    if (number == null) {
      return 'Enter a valid percentage';
    }

    if (number < 0 || number > 100) {
      return 'Percentage must be between 0 and 100';
    }

    return null;
  }

  String? _validateTargetPlots(String? value) {
    if (value == null || value.trim().isEmpty) {
      return null;
    }

    final number = int.tryParse(value.trim());

    if (number == null) {
      return 'Enter a valid whole number';
    }

    if (number <= 0) {
      return 'Number of plots must be greater than zero';
    }

    return null;
  }

  String? _validateLandArea(String? value) {
    final basicValidation = _validatePositiveNumber(value);

    if (basicValidation != null) {
      return basicValidation;
    }

    final enteredArea = double.tryParse(value!);
    final estimatedArea = _estimatedLandArea;

    if (enteredArea != null &&
        estimatedArea != null &&
        estimatedArea > 0) {
      final difference =
          ((enteredArea - estimatedArea).abs() / estimatedArea) * 100;

      if (difference > 20) {
        return 'Area differs significantly from Length × Width';
      }
    }

    return null;
  }

  String? _validatePlotLength(String? value) {
    final basicValidation = _validatePositiveNumber(value);

    if (basicValidation != null) {
      return basicValidation;
    }

    final plotLength = double.tryParse(value!);
    final landLength = _getValue(_lengthController);

    if (plotLength != null &&
        landLength != null &&
        plotLength > landLength) {
      return 'Plot length cannot exceed land length';
    }

    return null;
  }

  String? _validatePlotWidth(String? value) {
    final basicValidation = _validatePositiveNumber(value);

    if (basicValidation != null) {
      return basicValidation;
    }

    final plotWidth = double.tryParse(value!);
    final landWidth = _getValue(_widthController);

    if (plotWidth != null &&
        landWidth != null &&
        plotWidth > landWidth) {
      return 'Plot width cannot exceed land width';
    }

    return null;
  }

  String? _validateRoadWidth(String? value) {
    final basicValidation = _validatePositiveNumber(value);

    if (basicValidation != null) {
      return basicValidation;
    }

    final roadWidth = double.tryParse(value!);
    final landWidth = _getValue(_widthController);

    if (roadWidth != null &&
        landWidth != null &&
        roadWidth >= landWidth) {
      return 'Road width must be smaller than land width';
    }

    return null;
  }

  Widget _buildInputField({
    required String label,
    required String hint,
    required TextEditingController controller,
    required String? Function(String?) validator,
    TextInputType keyboardType =
        const TextInputType.numberWithOptions(decimal: true),
    String? suffix,
    bool optional = false,
    IconData? icon,
    void Function(String)? onChanged,
  }) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Text(
              label,
              style: TextStyle(
                color: AppTheme.textColor,
                fontSize: 14,
                fontWeight: FontWeight.w600,
              ),
            ),
            if (optional) ...[
              const SizedBox(width: 6),
              Text(
                '(Optional)',
                style: TextStyle(
                  color: AppTheme.secondaryColor,
                  fontSize: 12,
                ),
              ),
            ],
          ],
        ),
        const SizedBox(height: 8),
        TextFormField(
          controller: controller,
          keyboardType: keyboardType,
          validator: validator,
          onChanged: onChanged,
          style: TextStyle(
            color: AppTheme.textColor,
            fontSize: 15,
          ),
          decoration: InputDecoration(
            hintText: hint,
            hintStyle: TextStyle(
              color: AppTheme.secondaryColor.withOpacity(0.7),
            ),
            suffixText: suffix,
            suffixStyle: TextStyle(
              color: AppTheme.secondaryColor,
            ),
            prefixIcon: icon == null
                ? null
                : Icon(
                    icon,
                    color: AppTheme.secondaryColor,
                    size: 20,
                  ),
            filled: true,
            fillColor: AppTheme.surfaceColor,
            contentPadding: const EdgeInsets.symmetric(
              horizontal: 16,
              vertical: 16,
            ),
            border: OutlineInputBorder(
              borderRadius: BorderRadius.circular(12),
              borderSide: BorderSide(
                color: AppTheme.secondaryColor.withOpacity(0.2),
              ),
            ),
            enabledBorder: OutlineInputBorder(
              borderRadius: BorderRadius.circular(12),
              borderSide: BorderSide(
                color: AppTheme.secondaryColor.withOpacity(0.2),
              ),
            ),
            focusedBorder: OutlineInputBorder(
              borderRadius: BorderRadius.circular(12),
              borderSide: BorderSide(
                color: AppTheme.primaryColor,
                width: 1.5,
              ),
            ),
            errorBorder: OutlineInputBorder(
              borderRadius: BorderRadius.circular(12),
              borderSide: const BorderSide(
                color: Colors.red,
              ),
            ),
            focusedErrorBorder: OutlineInputBorder(
              borderRadius: BorderRadius.circular(12),
              borderSide: const BorderSide(
                color: Colors.red,
                width: 1.5,
              ),
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildProjectNameField() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          'Project Name',
          style: TextStyle(
            color: AppTheme.textColor,
            fontSize: 14,
            fontWeight: FontWeight.w600,
          ),
        ),
        const SizedBox(height: 8),
        TextFormField(
          controller: _projectNameController,
          validator: (value) {
            if (value == null || value.trim().isEmpty) {
              return 'Please enter a project name';
            }

            return null;
          },
          style: TextStyle(
            color: AppTheme.textColor,
            fontSize: 15,
          ),
          decoration: InputDecoration(
            hintText: 'e.g. Green Valley Layout',
            hintStyle: TextStyle(
              color: AppTheme.secondaryColor.withOpacity(0.7),
            ),
            prefixIcon: Icon(
              Icons.edit_outlined,
              color: AppTheme.secondaryColor,
              size: 20,
            ),
            filled: true,
            fillColor: AppTheme.surfaceColor,
            contentPadding: const EdgeInsets.symmetric(
              horizontal: 16,
              vertical: 16,
            ),
            border: OutlineInputBorder(
              borderRadius: BorderRadius.circular(12),
              borderSide: BorderSide(
                color: AppTheme.secondaryColor.withOpacity(0.2),
              ),
            ),
            enabledBorder: OutlineInputBorder(
              borderRadius: BorderRadius.circular(12),
              borderSide: BorderSide(
                color: AppTheme.secondaryColor.withOpacity(0.2),
              ),
            ),
            focusedBorder: OutlineInputBorder(
              borderRadius: BorderRadius.circular(12),
              borderSide: BorderSide(
                color: AppTheme.primaryColor,
                width: 1.5,
              ),
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildSectionTitle(
    String title,
    String subtitle,
    IconData icon,
  ) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Container(
          padding: const EdgeInsets.all(10),
          decoration: BoxDecoration(
            color: AppTheme.primaryColor.withOpacity(0.12),
            borderRadius: BorderRadius.circular(10),
          ),
          child: Icon(
            icon,
            color: AppTheme.primaryColor,
            size: 22,
          ),
        ),
        const SizedBox(width: 12),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                title,
                style: TextStyle(
                  color: AppTheme.textColor,
                  fontSize: 17,
                  fontWeight: FontWeight.bold,
                ),
              ),
              const SizedBox(height: 4),
              Text(
                subtitle,
                style: TextStyle(
                  color: AppTheme.secondaryColor,
                  fontSize: 12,
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }

  Widget _buildSectionCard({
    required Widget child,
  }) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        color: AppTheme.surfaceColor,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(
          color: AppTheme.secondaryColor.withOpacity(0.12),
        ),
      ),
      child: child,
    );
  }

  Widget _buildCalculationCard({
    required String title,
    required String value,
    required String subtitle,
    required IconData icon,
  }) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppTheme.primaryColor.withOpacity(0.08),
        borderRadius: BorderRadius.circular(14),
        border: Border.all(
          color: AppTheme.primaryColor.withOpacity(0.2),
        ),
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
                  style: TextStyle(
                    color: AppTheme.secondaryColor,
                    fontSize: 12,
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  value,
                  style: TextStyle(
                    color: AppTheme.textColor,
                    fontSize: 18,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                const SizedBox(height: 3),
                Text(
                  subtitle,
                  style: TextStyle(
                    color: AppTheme.secondaryColor,
                    fontSize: 11,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildLandAreaInformation() {
    final enteredArea = _enteredLandArea;
    final estimatedArea = _estimatedLandArea;

    if (enteredArea == null ||
        estimatedArea == null ||
        enteredArea <= 0 ||
        estimatedArea <= 0) {
      return const SizedBox.shrink();
    }

    final difference =
        ((enteredArea - estimatedArea).abs() / estimatedArea) * 100;

    final isConsistent = difference <= 5;

    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: isConsistent
            ? Colors.green.withOpacity(0.08)
            : Colors.orange.withOpacity(0.08),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(
          color: isConsistent
              ? Colors.green.withOpacity(0.3)
              : Colors.orange.withOpacity(0.3),
        ),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(
            isConsistent
                ? Icons.check_circle_outline
                : Icons.warning_amber_rounded,
            color: isConsistent ? Colors.green : Colors.orange,
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Text(
              isConsistent
                  ? 'Entered area and calculated area are reasonably consistent.'
                  : 'Entered area differs from Length × Width by ${difference.toStringAsFixed(1)}%. Please verify the values.',
              style: TextStyle(
                color: AppTheme.textColor,
                fontSize: 12,
              ),
            ),
          ),
        ],
      ),
    );
  }

  void _submitForm() {
    if (!_formKey.currentState!.validate()) {
      return;
    }

    final enteredArea = _enteredLandArea!;
    final estimatedArea = _estimatedLandArea;
    final plotArea = _plotArea!;
    final openSpace = _openSpacePercentage!;
    final targetPlots = _targetPlotsValue.trim().isNotEmpty
        ? _targetPlotsValue.trim()
        : _targetPlotsController.text.trim();

    final estimatedAreaText = estimatedArea != null
        ? '${_formatArea(estimatedArea)} m²'
        : 'Not calculated';

    final targetPlotsText =
        targetPlots.isNotEmpty ? targetPlots : 'Not specified';

    showDialog(
      context: context,
      builder: (context) {
        return AlertDialog(
          backgroundColor: AppTheme.surfaceColor,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(20),
          ),
          title: Row(
            children: [
              Icon(
                Icons.check_circle_outline,
                color: AppTheme.primaryColor,
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Text(
                  'Land Details Summary',
                  style: TextStyle(
                    color: AppTheme.textColor,
                    fontWeight: FontWeight.bold,
                  ),
                ),
              ),
            ],
          ),
          content: SingleChildScrollView(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                _buildSummaryItem(
                  'Project Name',
                  _projectNameController.text,
                ),
                _buildSummaryItem(
                  'Entered Land Area',
                  '${_formatArea(enteredArea)} m²',
                ),
                _buildSummaryItem(
                  'Calculated Land Area',
                  estimatedAreaText,
                ),
                _buildSummaryItem(
                  'Land Dimensions',
                  '${_lengthController.text} m × ${_widthController.text} m',
                ),
                _buildSummaryItem(
                  'Plot Dimensions',
                  '${_plotLengthController.text} m × ${_plotWidthController.text} m',
                ),
                _buildSummaryItem(
                  'Plot Area',
                  '${_formatArea(plotArea)} m²',
                ),
                _buildSummaryItem(
                  'Road Width',
                  '${_roadWidthController.text} m',
                ),
                _buildSummaryItem(
                  'Open Space',
                  '$openSpace%',
                ),
                _buildSummaryItem(
                  'Target Number of Plots',
                  targetPlotsText,
                ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context),
              child: Text(
                'Edit Details',
                style: TextStyle(
                  color: AppTheme.secondaryColor,
                ),
              ),
            ),
            ElevatedButton(
              onPressed: () {
                Navigator.pop(context);

                ScaffoldMessenger.of(context).showSnackBar(
                  const SnackBar(
                    content: Text(
                      'Land details validated successfully!',
                    ),
                  ),
                );
              },
              style: ElevatedButton.styleFrom(
                backgroundColor: AppTheme.primaryColor,
                foregroundColor: Colors.white,
              ),
              child: const Text('Confirm'),
            ),
          ],
        );
      },
    );
  }

  Widget _buildSummaryItem(String label, String value) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 8),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(
            child: Text(
              label,
              style: TextStyle(
                color: AppTheme.secondaryColor,
                fontSize: 13,
              ),
            ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Text(
              value,
              textAlign: TextAlign.right,
              style: TextStyle(
                color: AppTheme.textColor,
                fontWeight: FontWeight.w600,
                fontSize: 13,
              ),
            ),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppTheme.backgroundColor,
      appBar: AppBar(
        title: const Text('Land Details'),
        backgroundColor: AppTheme.backgroundColor,
        foregroundColor: AppTheme.textColor,
        elevation: 0,
      ),
      body: SafeArea(
        child: Form(
          key: _formKey,
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Configure Your Land',
                  style: TextStyle(
                    color: AppTheme.textColor,
                    fontSize: 24,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                const SizedBox(height: 8),
                Text(
                  'Enter the land dimensions and planning requirements to generate your subdivision layout.',
                  style: TextStyle(
                    color: AppTheme.secondaryColor,
                    fontSize: 14,
                    height: 1.5,
                  ),
                ),
                const SizedBox(height: 28),

                // PROJECT INFORMATION
                _buildSectionCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      _buildSectionTitle(
                        'Project Information',
                        'Basic details about your land project',
                        Icons.business_outlined,
                      ),
                      const SizedBox(height: 24),
                      _buildProjectNameField(),
                    ],
                  ),
                ),

                const SizedBox(height: 20),

                // LAND DIMENSIONS
                _buildSectionCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      _buildSectionTitle(
                        'Land Dimensions',
                        'Specify the total land area and dimensions',
                        Icons.landscape_outlined,
                      ),
                      const SizedBox(height: 24),

                      _buildInputField(
                        label: 'Total Land Area',
                        hint: 'Enter total land area',
                        controller: _areaController,
                        validator: _validateLandArea,
                        suffix: 'm²',
                        icon: Icons.square_foot,
                      ),

                      const SizedBox(height: 20),

                      Row(
                        children: [
                          Expanded(
                            child: _buildInputField(
                              label: 'Land Length',
                              hint: 'Length',
                              controller: _lengthController,
                              validator: _validatePositiveNumber,
                              suffix: 'm',
                            ),
                          ),
                          const SizedBox(width: 14),
                          Expanded(
                            child: _buildInputField(
                              label: 'Land Width',
                              hint: 'Width',
                              controller: _widthController,
                              validator: _validatePositiveNumber,
                              suffix: 'm',
                            ),
                          ),
                        ],
                      ),

                      const SizedBox(height: 20),

                      if (_estimatedLandArea != null)
                        _buildCalculationCard(
                          title: 'Estimated Land Area',
                          value:
                              '${_formatArea(_estimatedLandArea!)} m²',
                          subtitle: 'Length × Width',
                          icon: Icons.calculate_outlined,
                        ),

                      const SizedBox(height: 16),

                      _buildLandAreaInformation(),
                    ],
                  ),
                ),

                const SizedBox(height: 20),

                // PLOT REQUIREMENTS
                _buildSectionCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      _buildSectionTitle(
                        'Plot Requirements',
                        'Specify the dimensions of individual plots',
                        Icons.grid_view_outlined,
                      ),
                      const SizedBox(height: 24),

                      Row(
                        children: [
                          Expanded(
                            child: _buildInputField(
                              label: 'Plot Length',
                              hint: 'Length',
                              controller: _plotLengthController,
                              validator: _validatePlotLength,
                              suffix: 'm',
                            ),
                          ),
                          const SizedBox(width: 14),
                          Expanded(
                            child: _buildInputField(
                              label: 'Plot Width',
                              hint: 'Width',
                              controller: _plotWidthController,
                              validator: _validatePlotWidth,
                              suffix: 'm',
                            ),
                          ),
                        ],
                      ),

                      const SizedBox(height: 20),

                      if (_plotArea != null)
                        _buildCalculationCard(
                          title: 'Individual Plot Area',
                          value: '${_formatArea(_plotArea!)} m²',
                          subtitle: 'Plot Length × Plot Width',
                          icon: Icons.crop_square,
                        ),

                      const SizedBox(height: 20),

                      _buildInputField(
                        label: 'Target Number of Plots',
                        hint: 'e.g. 20',
                        controller: _targetPlotsController,
                        validator: _validateTargetPlots,
                        keyboardType: TextInputType.number,
                        onChanged: (value) {
                          setState(() {
                            _targetPlotsValue = value;
                          });
                        },
                        optional: true,
                        icon: Icons.numbers,
                      ),
                    ],
                  ),
                ),

                const SizedBox(height: 20),

                // INFRASTRUCTURE REQUIREMENTS
                _buildSectionCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      _buildSectionTitle(
                        'Infrastructure Requirements',
                        'Define roads and open spaces',
                        Icons.add_road,
                      ),
                      const SizedBox(height: 24),

                      _buildInputField(
                        label: 'Road Width',
                        hint: 'Enter road width',
                        controller: _roadWidthController,
                        validator: _validateRoadWidth,
                        suffix: 'm',
                        icon: Icons.add_road,
                      ),

                      const SizedBox(height: 20),

                      _buildInputField(
                        label: 'Open Space Percentage',
                        hint: 'e.g. 10',
                        controller: _openSpaceController,
                        validator: _validateOpenSpace,
                        suffix: '%',
                        icon: Icons.park_outlined,
                      ),

                      const SizedBox(height: 12),

                      Container(
                        padding: const EdgeInsets.all(12),
                        decoration: BoxDecoration(
                          color: AppTheme.primaryColor.withOpacity(0.06),
                          borderRadius: BorderRadius.circular(10),
                        ),
                        child: Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Icon(
                              Icons.info_outline,
                              color: AppTheme.primaryColor,
                              size: 18,
                            ),
                            const SizedBox(width: 8),
                            Expanded(
                              child: Text(
                                'Open space includes parks, green areas and other common spaces in the layout.',
                                style: TextStyle(
                                  color: AppTheme.secondaryColor,
                                  fontSize: 12,
                                  height: 1.5,
                                ),
                              ),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),

                const SizedBox(height: 30),

                // CONTINUE BUTTON
                SizedBox(
                  width: double.infinity,
                  height: 56,
                  child: ElevatedButton(
                    onPressed: _submitForm,
                    style: ElevatedButton.styleFrom(
                      backgroundColor: AppTheme.primaryColor,
                      foregroundColor: Colors.white,
                      elevation: 0,
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(14),
                      ),
                    ),
                    child: Row(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        const Text(
                          'Continue',
                          style: TextStyle(
                            fontSize: 16,
                            fontWeight: FontWeight.bold,
                          ),
                        ),
                        const SizedBox(width: 10),
                        const Icon(Icons.arrow_forward_rounded),
                      ],
                    ),
                  ),
                ),

                const SizedBox(height: 20),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

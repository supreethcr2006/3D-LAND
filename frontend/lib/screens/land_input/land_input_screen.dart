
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

  @override
  void dispose() {
    _projectNameController.dispose();
    _areaController.dispose();
    _lengthController.dispose();
    _widthController.dispose();
    _plotLengthController.dispose();
    _plotWidthController.dispose();
    _roadWidthController.dispose();
    super.dispose();
  }

  Widget _buildInputField({
    required String label,
    required String hint,
    required TextEditingController controller,
    required IconData icon,
    TextInputType keyboardType = TextInputType.text,
  }) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: const TextStyle(
            color: AppTheme.textColor,
            fontWeight: FontWeight.w600,
            fontSize: 14,
          ),
        ),
        const SizedBox(height: 9),
        TextFormField(
          controller: controller,
          keyboardType: keyboardType,
          style: const TextStyle(color: AppTheme.textColor),
          decoration: InputDecoration(
            hintText: hint,
            prefixIcon: Icon(icon, color: AppTheme.secondaryColor),
            filled: true,
            fillColor: AppTheme.surfaceColor,
            hintStyle: const TextStyle(
              color: AppTheme.secondaryColor,
              fontSize: 13,
            ),
            border: OutlineInputBorder(
              borderRadius: BorderRadius.circular(12),
              borderSide: BorderSide.none,
            ),
          ),
          validator: (value) {
            if (value == null || value.trim().isEmpty) {
              return 'Please enter $label';
            }

            if (keyboardType == const TextInputType.numberWithOptions(
              decimal: true,
            )) {
              if (double.tryParse(value.trim()) == null ||
                  double.parse(value.trim()) <= 0) {
                return 'Enter a valid positive number';
              }
            }

            return null;
          },
        ),
      ],
    );
  }

  Widget _buildSectionTitle(String title, String subtitle) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          title,
          style: const TextStyle(
            fontSize: 19,
            fontWeight: FontWeight.bold,
            color: AppTheme.textColor,
          ),
        ),
        const SizedBox(height: 5),
        Text(
          subtitle,
          style: const TextStyle(
            fontSize: 13,
            color: AppTheme.secondaryColor,
          ),
        ),
      ],
    );
  }

  void _submitForm() {
    if (_formKey.currentState!.validate()) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text(
            'Land details captured successfully!',
          ),
        ),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Land Details'),
      ),
      body: SafeArea(
        child: Form(
          key: _formKey,
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Enter Your Land Details',
                  style: TextStyle(
                    fontSize: 25,
                    fontWeight: FontWeight.bold,
                    color: AppTheme.textColor,
                  ),
                ),
                const SizedBox(height: 8),
                const Text(
                  'Provide the basic information about your land to begin planning.',
                  style: TextStyle(
                    fontSize: 14,
                    height: 1.5,
                    color: AppTheme.secondaryColor,
                  ),
                ),
                const SizedBox(height: 28),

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
                  'Land Dimensions',
                  'Enter the approximate land measurements in metres.',
                ),
                const SizedBox(height: 18),

                _buildInputField(
                  label: 'Land Area (m²)',
                  hint: 'e.g. 5000',
                  controller: _areaController,
                  icon: Icons.square_foot,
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
                        keyboardType: const TextInputType.numberWithOptions(
                          decimal: true,
                        ),
                      ),
                    ),
                  ],
                ),

                const SizedBox(height: 28),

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

                const SizedBox(height: 32),

                SizedBox(
                  width: double.infinity,
                  height: 54,
                  child: ElevatedButton.icon(
                    onPressed: _submitForm,
                    icon: const Icon(Icons.arrow_forward_rounded),
                    label: const Text(
                      'Continue',
                      style: TextStyle(
                        fontSize: 16,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    style: ElevatedButton.styleFrom(
                      backgroundColor: AppTheme.primaryColor,
                      foregroundColor: Colors.white,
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

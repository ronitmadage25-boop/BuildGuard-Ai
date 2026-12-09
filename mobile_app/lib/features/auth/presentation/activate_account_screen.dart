import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../../core/models/auth_models.dart';
import '../../../core/network/api_client.dart';
import '../../../core/theme/app_colors.dart';
import '../../../shared/widgets/app_widgets.dart';

class ActivateAccountScreen extends StatefulWidget {
  const ActivateAccountScreen({
    super.key,
    required this.apiClient,
    this.initialToken,
  });

  final ApiClient apiClient;
  final String? initialToken;

  @override
  State<ActivateAccountScreen> createState() => _ActivateAccountScreenState();
}

class _ActivateAccountScreenState extends State<ActivateAccountScreen> {
  final _tokenController = TextEditingController();
  final _formKey = GlobalKey<FormState>();
  final _passwordController = TextEditingController();
  final _confirmPasswordController = TextEditingController();

  bool _isValidating = false;
  bool _isActivating = false;
  bool _obscurePassword = true;
  bool _obscureConfirm = true;
  String? _validatedToken;
  ActivationTokenValidation? _validationInfo;
  String? _errorMessage;
  ActivationResult? _activationSuccess;

  @override
  void initState() {
    super.initState();
    final initial = widget.initialToken?.trim();
    if (initial != null && initial.isNotEmpty) {
      _tokenController.text = initial;
      _validateToken();
    }
  }

  @override
  void dispose() {
    _tokenController.dispose();
    _passwordController.dispose();
    _confirmPasswordController.dispose();
    super.dispose();
  }

  /// Accept either a full portal URL (?token=...) or a raw single-use token.
  static String _extractToken(String rawInput) {
    final trimmed = rawInput.trim();
    if (trimmed.isEmpty) {
      return '';
    }
    final parsed = Uri.tryParse(trimmed);
    if (parsed != null && parsed.queryParameters.containsKey('token')) {
      return (parsed.queryParameters['token'] ?? '').trim();
    }
    return trimmed;
  }

  Future<void> _pasteFromClipboard() async {
    final data = await Clipboard.getData(Clipboard.kTextPlain);
    final text = data?.text?.trim() ?? '';
    if (text.isEmpty || !mounted) {
      return;
    }
    setState(() {
      _tokenController.text = text;
      _validatedToken = null;
      _validationInfo = null;
      _errorMessage = null;
    });
    await _validateToken();
  }

  Future<void> _validateToken() async {
    FocusScope.of(context).unfocus();
    final extracted = _extractToken(_tokenController.text);
    if (extracted.isEmpty) {
      setState(() {
        _errorMessage = 'Enter or paste your activation link or token.';
        _validationInfo = null;
        _validatedToken = null;
      });
      return;
    }

    setState(() {
      _isValidating = true;
      _errorMessage = null;
      _validationInfo = null;
      _validatedToken = null;
    });

    try {
      final info = await widget.apiClient.validateActivationToken(extracted);
      if (!mounted) {
        return;
      }
      setState(() {
        _validationInfo = info;
        _validatedToken = extracted;
      });
    } on ApiException catch (err) {
      if (mounted) {
        setState(() => _errorMessage = err.message);
      }
    } catch (_) {
      if (mounted) {
        setState(
          () => _errorMessage =
              'Unable to verify the activation link. Check your network connection.',
        );
      }
    } finally {
      if (mounted) {
        setState(() => _isValidating = false);
      }
    }
  }

  Future<void> _submitActivation() async {
    FocusScope.of(context).unfocus();
    setState(() => _errorMessage = null);

    if (!(_formKey.currentState?.validate() ?? false)) {
      return;
    }
    final token = _validatedToken ?? _extractToken(_tokenController.text);
    if (token.isEmpty) {
      setState(() => _errorMessage = 'Activation token is required.');
      return;
    }

    setState(() => _isActivating = true);
    try {
      final result = await widget.apiClient.activateAccount(
        token: token,
        password: _passwordController.text,
      );
      _passwordController.clear();
      _confirmPasswordController.clear();
      if (!mounted) {
        return;
      }
      setState(() => _activationSuccess = result);
    } on ApiException catch (err) {
      if (mounted) {
        setState(() => _errorMessage = err.message);
      }
    } catch (_) {
      if (mounted) {
        setState(
          () => _errorMessage =
              'Could not activate account. Please retry or request a new link.',
        );
      }
    } finally {
      if (mounted) {
        setState(() => _isActivating = false);
      }
    }
  }

  String? _validatePassword(String? value) {
    final v = value ?? '';
    if (v.length < 8) {
      return 'Minimum 8 characters required.';
    }
    if (!RegExp(r'[A-Z]').hasMatch(v) ||
        !RegExp(r'[a-z]').hasMatch(v) ||
        !RegExp(r'[0-9]').hasMatch(v)) {
      return 'Include uppercase, lowercase, and at least one number.';
    }
    return null;
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        title: const Text('Activate Account'),
      ),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 20),
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 460),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Container(
                    padding: const EdgeInsets.all(18),
                    decoration: BoxDecoration(
                      color: AppColors.midnightNavy,
                      borderRadius: BorderRadius.circular(AppRadius.md),
                    ),
                    child: const Row(
                      children: [
                        BrandLogoMark(
                          size: 42,
                          dark: true,
                          variant: BrandMarkVariant.corporateShield,
                        ),
                        SizedBox(width: 12),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                'Employee Onboarding',
                                style: TextStyle(
                                  fontSize: 16,
                                  fontWeight: FontWeight.w700,
                                  color: AppColors.white,
                                ),
                              ),
                              SizedBox(height: 2),
                              Text(
                                'AI-Powered Calling & Real Estate Management',
                                style: TextStyle(
                                  fontSize: 12,
                                  color: Color(0xFFCBD5E1),
                                ),
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 16),
                  if (_errorMessage != null) ...[
                    AppBanner(
                      title: 'Activation issue',
                      message: _errorMessage!,
                      tone: BannerTone.error,
                    ),
                    const SizedBox(height: 16),
                  ],
                  if (_activationSuccess != null) ...[
                    AppCard(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          AppBanner(
                            title: 'Account activated',
                            message:
                                '${_activationSuccess!.message} Sign in with ${_activationSuccess!.email}.',
                            tone: BannerTone.success,
                          ),
                          const SizedBox(height: 16),
                          ElevatedButton(
                            onPressed: () {
                              Navigator.of(context).pop(_activationSuccess!.email);
                            },
                            child: const Text('Proceed to Sign In'),
                          ),
                        ],
                      ),
                    ),
                  ] else ...[
                    AppCard(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          const Text(
                            '1. Verify activation link or token',
                            style: TextStyle(
                              fontSize: 15,
                              fontWeight: FontWeight.w600,
                              color: AppColors.primaryText,
                            ),
                          ),
                          const SizedBox(height: 6),
                          const Text(
                            'Paste the invite URL or single-use activation token shared by your administrator.',
                            style: TextStyle(
                              fontSize: 12,
                              color: AppColors.secondaryText,
                            ),
                          ),
                          const SizedBox(height: 12),
                          TextField(
                            controller: _tokenController,
                            maxLines: 2,
                            minLines: 1,
                            enabled: !_isValidating && !_isActivating,
                            onChanged: (_) {
                              if (_validationInfo != null || _errorMessage != null) {
                                setState(() {
                                  _validationInfo = null;
                                  _validatedToken = null;
                                  _errorMessage = null;
                                });
                              }
                            },
                            decoration: InputDecoration(
                              labelText: 'Activation Link or Token',
                              hintText: 'https://.../activate?token=... or token',
                              suffixIcon: IconButton(
                                tooltip: 'Paste from clipboard',
                                icon: const Icon(Icons.content_paste_outlined),
                                onPressed: (_isValidating || _isActivating)
                                    ? null
                                    : _pasteFromClipboard,
                              ),
                            ),
                          ),
                          const SizedBox(height: 12),
                          OutlinedButton.icon(
                            onPressed: (_isValidating || _isActivating)
                                ? null
                                : _validateToken,
                            icon: _isValidating
                                ? const SizedBox(
                                    width: 16,
                                    height: 16,
                                    child: CircularProgressIndicator(
                                      strokeWidth: 2,
                                    ),
                                  )
                                : const Icon(Icons.verified_user_outlined),
                            label: Text(
                              _isValidating
                                  ? 'Verifying...'
                                  : 'Verify Activation Link',
                            ),
                          ),
                        ],
                      ),
                    ),
                    if (_validationInfo != null) ...[
                      const SizedBox(height: 16),
                      AppCard(
                        child: Form(
                          key: _formKey,
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              const AppBanner(
                                title: 'Invitation verified',
                                message:
                                    'Create a strong password to complete activation.',
                                tone: BannerTone.success,
                              ),
                              const SizedBox(height: 14),
                              Wrap(
                                spacing: 8,
                                runSpacing: 6,
                                children: [
                                  AppBadge(
                                    label: _validationInfo!.role,
                                    tone: BadgeTone.primary,
                                  ),
                                  AppBadge(
                                    label: _validationInfo!.companyName,
                                    tone: BadgeTone.neutral,
                                  ),
                                ],
                              ),
                              const SizedBox(height: 10),
                              Text(
                                _validationInfo!.fullName,
                                style: const TextStyle(
                                  fontSize: 15,
                                  fontWeight: FontWeight.w600,
                                  color: AppColors.primaryText,
                                ),
                              ),
                              Text(
                                _validationInfo!.email,
                                style: const TextStyle(
                                  fontSize: 13,
                                  color: AppColors.secondaryText,
                                ),
                              ),
                              const SizedBox(height: 16),
                              const Text(
                                '2. Set your password',
                                style: TextStyle(
                                  fontSize: 15,
                                  fontWeight: FontWeight.w600,
                                  color: AppColors.primaryText,
                                ),
                              ),
                              const SizedBox(height: 10),
                              TextFormField(
                                controller: _passwordController,
                                obscureText: _obscurePassword,
                                enabled: !_isActivating,
                                decoration: InputDecoration(
                                  labelText: 'Set Password',
                                  helperText:
                                      'At least 8 characters with upper, lower, and digit',
                                  prefixIcon: const Icon(Icons.lock_outline),
                                  suffixIcon: IconButton(
                                    onPressed: () => setState(
                                      () =>
                                          _obscurePassword = !_obscurePassword,
                                    ),
                                    icon: Icon(
                                      _obscurePassword
                                          ? Icons.visibility_outlined
                                          : Icons.visibility_off_outlined,
                                    ),
                                  ),
                                ),
                                validator: _validatePassword,
                              ),
                              const SizedBox(height: 12),
                              TextFormField(
                                controller: _confirmPasswordController,
                                obscureText: _obscureConfirm,
                                enabled: !_isActivating,
                                decoration: InputDecoration(
                                  labelText: 'Confirm Password',
                                  prefixIcon:
                                      const Icon(Icons.lock_reset_outlined),
                                  suffixIcon: IconButton(
                                    onPressed: () => setState(
                                      () => _obscureConfirm = !_obscureConfirm,
                                    ),
                                    icon: Icon(
                                      _obscureConfirm
                                          ? Icons.visibility_outlined
                                          : Icons.visibility_off_outlined,
                                    ),
                                  ),
                                ),
                                validator: (value) {
                                  if ((value ?? '').isEmpty) {
                                    return 'Please confirm your password.';
                                  }
                                  if (value != _passwordController.text) {
                                    return 'Passwords do not match.';
                                  }
                                  return null;
                                },
                              ),
                              const SizedBox(height: 18),
                              ElevatedButton(
                                onPressed:
                                    _isActivating ? null : _submitActivation,
                                child: _isActivating
                                    ? const SizedBox(
                                        width: 18,
                                        height: 18,
                                        child: CircularProgressIndicator(
                                          strokeWidth: 2,
                                          color: AppColors.white,
                                        ),
                                      )
                                    : const Text('Activate Account'),
                              ),
                            ],
                          ),
                        ),
                      ),
                    ],
                  ],
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

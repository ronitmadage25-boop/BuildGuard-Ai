import logoHorizontalDarkPng from '../assets/branding/logo-horizontal-dark.png'
import logoHorizontalDarkWebp from '../assets/branding/logo-horizontal-dark.webp'
import logoHorizontalCompactDarkWebp from '../assets/branding/logo-horizontal-compact-dark.webp'
import logoHorizontalCompactWebp from '../assets/branding/logo-horizontal-compact.webp'
import logoHorizontalPng from '../assets/branding/logo-horizontal.png'
import logoHorizontalWebp from '../assets/branding/logo-horizontal.webp'
import logoMonochromeDarkPng from '../assets/branding/logo-monochrome-dark.png'
import logoMonochromeLightPng from '../assets/branding/logo-monochrome-light.png'
import logoShieldDarkWebp from '../assets/branding/logo-shield-dark.webp'
import logoShieldStackedWebp from '../assets/branding/logo-shield-stacked.webp'
import logoShieldWebp from '../assets/branding/logo-shield.webp'
import logoStackedDarkPng from '../assets/branding/logo-stacked-dark.png'
import logoStackedDarkWebp from '../assets/branding/logo-stacked-dark.webp'
import logoStackedPng from '../assets/branding/logo-stacked.png'
import logoStackedWebp from '../assets/branding/logo-stacked.webp'

export const BRAND_CONFIG = {
  productName: 'BuildGuard AI',
  tagline: 'AI-Powered Calling & Real Estate Management',
  pageTitle: 'BuildGuard AI — AI-Powered Calling & Real Estate Management',
  colors: {
    deepNavy: '#021F3A',
    corporateNavy: '#011933',
    royalBlue: '#004CF1',
    secondaryBlue: '#005BA9',
    tealAccent: '#01A699',
    taglineSlate: '#424D5A',
    surfaceLight: '#F8FAFC',
    surfaceWhite: '#FFFFFF',
  },
  logos: {
    horizontal: {
      light: logoHorizontalWebp,
      dark: logoHorizontalDarkWebp,
      lightPng: logoHorizontalPng,
      darkPng: logoHorizontalDarkPng,
    },
    horizontalCompact: {
      light: logoHorizontalCompactWebp,
      dark: logoHorizontalCompactDarkWebp,
    },
    stacked: {
      light: logoStackedWebp,
      dark: logoStackedDarkWebp,
      lightPng: logoStackedPng,
      darkPng: logoStackedDarkPng,
    },
    shield: {
      light: logoShieldWebp,
      dark: logoShieldDarkWebp,
      stackedLight: logoShieldStackedWebp,
    },
    monochrome: {
      dark: logoMonochromeDarkPng,
      light: logoMonochromeLightPng,
    },
  },
} as const

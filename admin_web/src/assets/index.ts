import constructionSiteImg from './construction_site.jpg'
import heroResidenceImg from './hero_residence.jpg'
import propertyCommercialImg from './property_commercial.jpg'
import propertyResidentialImg from './property_residential.jpg'

export {
  constructionSiteImg,
  heroResidenceImg,
  propertyCommercialImg,
  propertyResidentialImg,
}

export function getProjectShowcaseImage(projectType?: string | null): string {
  if ((projectType || '').toUpperCase() === 'COMMERCIAL') {
    return propertyCommercialImg
  }
  return propertyResidentialImg
}

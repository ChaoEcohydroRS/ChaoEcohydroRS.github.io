// Site-wide identity and links. Edit here; every page reads from this file.

export const SITE = {
	name: 'Chao Wang',
	role: 'Research Assistant Professor',
	department: 'Department of Earth, Marine and Environmental Sciences',
	institution: 'University of North Carolina at Chapel Hill',
	lead: 'I develop GeoAI methods that combine satellite, airborne, and field data, and I apply them to coastal processes and precision forestry in the southeastern United States.',
	description:
		'Chao Wang is a Research Assistant Professor at UNC-Chapel Hill working on GeoAI, coastal processes, and precision forestry with satellite, airborne, and field data.',
};

export const NAV = [
	{ label: 'Research', href: '/research/' },
	{ label: 'Publications', href: '/publications/' },
	{ label: 'Talks', href: '/talks/' },
	{ label: 'Teaching', href: '/teaching/' },
	{ label: 'CV', href: '/cv/' },
];

export const CONTACT = {
	email: 'chao.wang@unc.edu',
	addressLines: ['104 South Rd., CB #3315', 'Chapel Hill, NC 27599-3315'],
};

export const PROFILES = [
	{ label: 'Google Scholar', href: 'https://scholar.google.com/citations?user=Q0IKlZwAAAAJ&hl=en' },
	{ label: 'GitHub', href: 'https://github.com/ChaoEcohydroRS' },
];

/**
 * The downloadable CV. Put the PDF at public/files/Chao-Wang-CV.pdf and the
 * "Download CV (PDF)" links appear automatically; until then only the CV page is linked.
 */
export const CV_PDF = '/files/Chao-Wang-CV.pdf';

/**
 * A portrait photo. Save it as public/images/portrait.jpg and it appears in the About
 * section of the homepage. Until then the section is shown without a photo.
 */
export const PORTRAIT = '/images/portrait.jpg';

/** The site owner's name as it appears in author lists (used to set it in bold). */
export const OWNER_SURNAME = 'Wang';
export const OWNER_GIVEN = 'Chao';

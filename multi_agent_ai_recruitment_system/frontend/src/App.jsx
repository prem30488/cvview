import { Fragment, useEffect, useState } from 'react';

const API = (import.meta.env.VITE_API_URL || 'http://localhost:8009').replace(/\/$/, '');

const EMPTY_CELL = '—';
const MONTH_INDEX = {
  jan: 0, feb: 1, mar: 2, apr: 3, may: 4, jun: 5,
  jul: 6, aug: 7, sep: 8, oct: 9, nov: 10, dec: 11
};

function hasEducationData(value) {
  return Array.isArray(value) && value.some(entry => {
    if (typeof entry === 'string') return Boolean(entry.trim());
    return entry && typeof entry === 'object' &&
      Object.values(entry).some(field => field != null && String(field).trim() && String(field).trim() !== EMPTY_CELL);
  });
}

function profileWithResumeDetails(profile, currentResume) {
  const parsedProfile = currentResume?.details?.parsed_profile;
  if (!parsedProfile) return profile;
  return {
    ...(profile || {}),
    education_details: hasEducationData(profile?.education_details)
      ? profile.education_details
      : parsedProfile.education_details || [],
    certifications: Array.isArray(profile?.certifications)
      ? profile.certifications
      : parsedProfile.certifications || [],
    achievements_and_awards: Array.isArray(profile?.achievements_and_awards)
      ? profile.achievements_and_awards
      : parsedProfile.achievements_and_awards || []
  };
}

const DATE_MONTH_NAMES = 'Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?';
const DATE_TOKEN_PATTERN = new RegExp(
  `\\b(?:(?:${DATE_MONTH_NAMES})\\s+\\d{1,2},?\\s+(?:19|20)\\d{2}|\\d{1,2}\\s+(?:${DATE_MONTH_NAMES})\\s+(?:19|20)\\d{2}|(?:${DATE_MONTH_NAMES})\\s*(?:/|\\s)\\s*(?:19|20)\\d{2}|\\d{1,2}[./-]\\d{1,2}[./-](?:19|20)\\d{2}|(?:19|20)\\d{2}[./-]\\d{1,2}(?:[./-]\\d{1,2})?|\\d{1,2}[./-](?:19|20)\\d{2}|(?:19|20)\\d{2}|present|current|now)\\b`,
  'gi'
);
const MONTH_LABELS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

function parseDateToken(value) {
  const text = value.trim();
  const currentMatch = text.match(/^(present|current|now)$/i);
  if (currentMatch) {
    const now = new Date();
    return {
      text,
      display: currentMatch[1][0].toUpperCase() + currentMatch[1].slice(1).toLowerCase(),
      year: now.getFullYear(),
      month: now.getMonth()
    };
  }

  const monthDayYear = text.match(new RegExp(`^(${DATE_MONTH_NAMES})\\s+\\d{1,2},?\\s+((?:19|20)\\d{2})$`, 'i'));
  const dayMonthYear = text.match(new RegExp(`^\\d{1,2}\\s+(${DATE_MONTH_NAMES})\\s+((?:19|20)\\d{2})$`, 'i'));
  const namedMonthYear = text.match(new RegExp(`^(${DATE_MONTH_NAMES})\\s*(?:/|\\s)\\s*((?:19|20)\\d{2})$`, 'i'));
  if (monthDayYear || dayMonthYear || namedMonthYear) {
    const match = monthDayYear || dayMonthYear || namedMonthYear;
    const month = MONTH_INDEX[match[1].slice(0, 3).toLowerCase()];
    const year = Number(match[2]);
    return { text, display: `${MONTH_LABELS[month]} ${year}`, year, month };
  }

  const numeric = text.match(/^(\d{1,4})[./-](\d{1,4})(?:[./-](\d{1,4}))?$/);
  if (numeric) {
    let year;
    let month;
    if (numeric[1].length === 4) {
      year = Number(numeric[1]);
      month = Number(numeric[2]) - 1;
    } else if (numeric[3]) {
      const first = Number(numeric[1]);
      const second = Number(numeric[2]);
      year = Number(numeric[3]);
      month = first > 12 ? second - 1 : second > 12 ? first - 1 : second - 1;
    } else {
      month = Number(numeric[1]) - 1;
      year = Number(numeric[2]);
    }
    if (month >= 0 && month < 12 && year >= 1900 && year <= 2099) {
      return { text, display: `${MONTH_LABELS[month]} ${year}`, year, month };
    }
    return null;
  }

  const year = text.match(/^(19|20)\d{2}$/);
  if (year) {
    const number = Number(text);
    return { text, display: text, year: number, month: 0 };
  }
  return null;
}

function extractDateTokens(text) {
  return [...text.matchAll(DATE_TOKEN_PATTERN)].map(match => {
    const parsed = parseDateToken(match[0]);
    return parsed ? {
      ...parsed,
      index: match.index,
      end: match.index + match[0].length
    } : null;
  }).filter(Boolean);
}

function dateRangeFromTokens(from, to, text) {
  return {
    from: from.display,
    to: to.display,
    text,
    fromYear: from.year,
    fromMonth: from.month,
    toYear: to.year,
    toMonth: to.month
  };
}

function extractDateRange(text) {
  const tokens = extractDateTokens(text);
  for (let index = 0; index < tokens.length - 1; index += 1) {
    const from = tokens[index];
    const to = tokens[index + 1];
    const separator = text.slice(from.end, to.index);
    if (/^\s*(?:-|–|—|to|until)\s*$/i.test(separator)) {
      return dateRangeFromTokens(from, to, text.slice(from.index, to.end));
    }
  }
  return null;
}

function experienceDuration(range) {
  if (!range || !Number.isFinite(range.toYear)) return EMPTY_CELL;
  const months = Math.max(0, (range.toYear - range.fromYear) * 12 + range.toMonth - range.fromMonth);
  const years = Math.floor(months / 12);
  const remainingMonths = months % 12;
  const parts = [];
  if (years) parts.push(`${years} ${years === 1 ? 'year' : 'years'}`);
  if (remainingMonths) parts.push(`${remainingMonths} ${remainingMonths === 1 ? 'month' : 'months'}`);
  return parts.join(' ') || 'Less than 1 month';
}

function normalizeExperience(value) {
  const structured = value?.entries || value?.experiences;
  if (Array.isArray(structured)) {
    return structured.map(entry => ({
      from: entry.from || entry.start_date || EMPTY_CELL,
      to: entry.to || entry.end_date || EMPTY_CELL,
      duration: entry.duration || EMPTY_CELL,
      company: entry.company || entry.company_name || EMPTY_CELL,
      designation: entry.designation || entry.title || entry.role || EMPTY_CELL,
      description: entry.description || ''
    }));
  }

  const sourceLines = (Array.isArray(value?.details) ? value.details : typeof value === 'string' ? value.split(/\r?\n/) : [])
    .map(line => String(line).trim())
    .filter(line => line && !/^(?:experience|work experience|professional experience|employment history)$/i.test(line));
  if (!sourceLines.length) return [];

  const bulletPattern = /^[•*\-\u2022\u25cf]/;
  const rolePattern = /\b(engineer|developer|manager|analyst|analytic|designer|consultant|director|lead|intern|specialist|administrator|architect|officer|associate|executive|teacher|scientist|technician|doctor|coordinator|coordinate|pharmacist|researcher|nurse)\b/i;
  const companyPattern = /\b(incorporated|inc\.?|corporation|corp\.?|limited|ltd\.?|llc|plc|gmbh|company|technologies|solutions|international|healthcare|hospital|university|foundation|group)\b/i;
  const lines = [];
  for (let index = 0; index < sourceLines.length; index += 1) {
    const line = sourceLines[index];
    const nextLine = sourceLines[index + 1];
    const endsWithPartialDateRange = /(?:19|20)\d{2}\s*(?:-|–|—|to|until)\s*$/i.test(line);
    const nextStartsWithDate = nextLine && extractDateTokens(nextLine)[0]?.index === 0;
    lines.push(endsWithPartialDateRange && nextStartsWithDate ? `${line} ${nextLine}` : line);
    if (endsWithPartialDateRange && nextStartsWithDate) index += 1;
  }

  const headerDateTokens = group => {
    const tokens = [];
    for (const line of group) {
      if (bulletPattern.test(line)) break;
      tokens.push(...extractDateTokens(line));
    }
    return tokens;
  };
  const groups = [];
  for (const line of lines) {
    const range = extractDateRange(line);
    const dateTokens = extractDateTokens(line);
    const startsWithDate = dateTokens[0]?.index === 0;
    const isDateHeader = startsWithDate || (
      range && !bulletPattern.test(line) && line.length < 180 && !/[.!?]$/.test(line)
    );
    const currentGroup = groups[groups.length - 1];
    const currentHasDescription = currentGroup?.some(item => bulletPattern.test(item));
    const currentDates = currentGroup ? headerDateTokens(currentGroup) : [];
    if (currentGroup && isDateHeader && (currentHasDescription || currentDates.length >= 2)) {
      let remaining = line;
      for (const token of dateTokens.slice().reverse()) {
        remaining = remaining.slice(0, token.index) + remaining.slice(token.end);
      }
      const dateOnlyLine = !remaining
        .replace(/^\s*(?:\d+(?:\.\d+)?\s*(?:years?|months?|days?)\s*)+$/i, '')
        .replace(/[\s,|]+/g, '')
        .trim();
      const pendingHeader = [];
      if (dateOnlyLine && currentHasDescription) {
        const trailingHeader = [];
        while (currentGroup.length && trailingHeader.length < 2) {
          const candidate = currentGroup[currentGroup.length - 1].trim();
          if (bulletPattern.test(candidate) || /[.!?]$/.test(candidate)) break;
          trailingHeader.unshift(candidate);
          currentGroup.pop();
        }
        if (trailingHeader.length && rolePattern.test(trailingHeader[0])) {
          pendingHeader.push(...trailingHeader);
        } else {
          currentGroup.push(...trailingHeader);
        }
      }
      groups.push(pendingHeader);
    }
    if (!groups.length) groups.push([]);
    groups[groups.length - 1].push(line);
  }

  return groups.map(group => {
    const range = group.map(extractDateRange).find(Boolean) || (() => {
      const dates = headerDateTokens(group);
      if (dates.length >= 2) return dateRangeFromTokens(dates[0], dates[1], '');
      if (dates.length === 1) {
        return {
          from: dates[0].display,
          to: EMPTY_CELL,
          fromYear: dates[0].year,
          fromMonth: dates[0].month,
          toYear: Number.NaN,
          toMonth: Number.NaN
        };
      }
      return null;
    })();
    const contentLines = group.map(line => {
      const lineRange = extractDateRange(line);
      let cleaned = line;
      if (lineRange) {
        cleaned = line.replace(lineRange.text, '');
      } else {
        for (const token of extractDateTokens(line).reverse()) {
          cleaned = cleaned.slice(0, token.index) + cleaned.slice(token.end);
        }
      }
      cleaned = cleaned.replace(/^\s*(?:\d+(?:\.\d+)?\s*(?:years?|months?|days?)\s*)+$/i, '');
      return cleaned.replace(/^[\s,|:;]+|[\s,|:;]+$/g, '').trim();
    });
    const headerIndices = [];
    for (const [index, line] of contentLines.entries()) {
      if (bulletPattern.test(line)) break;
      if (line) headerIndices.push(index);
    }
    const roleAtIndex = headerIndices.find(index => {
      const match = contentLines[index].match(/^(.+?)\s+(?:at|@)\s+(.+)$/i);
      return match && rolePattern.test(match[1]);
    });
    const roleAt = roleAtIndex === undefined
      ? null
      : contentLines[roleAtIndex].match(/^(.+?)\s+(?:at|@)\s+(.+)$/i);
    const roleIndex = headerIndices.find(index => rolePattern.test(contentLines[index]));
    const designationIndex = roleIndex ?? (
      headerIndices.length > 1 || (headerIndices[0] !== undefined && !companyPattern.test(contentLines[headerIndices[0]]))
        ? headerIndices[0]
        : undefined
    );
    let designation = roleAt?.[1]?.trim() || (designationIndex !== undefined ? contentLines[designationIndex] : '');
    let company = roleAt?.[2]?.trim() || '';
    const consumed = new Set(roleAtIndex === undefined ? [] : [roleAtIndex]);
    if (!roleAt && designationIndex !== undefined) consumed.add(designationIndex);
    if (!company && !roleAt) {
      const companyIndices = headerIndices.filter(index => index !== designationIndex);
      if (companyIndices.length) {
        company = companyIndices.map(index => contentLines[index]).join(' ').replace(/\s*\/\s*/g, ' / ');
        companyIndices.forEach(index => consumed.add(index));
      }
    }
    for (const [index, line] of contentLines.entries()) {
      if (!line) continue;
      if (consumed.has(index)) continue;
      if (!designation && rolePattern.test(line)) {
        designation = line;
        consumed.add(index);
      } else if (!company && !bulletPattern.test(line) && !rolePattern.test(line)) {
        company = line.replace(/\s*\/\s*/g, ' / ');
        consumed.add(index);
      }
    }
    const description = contentLines.filter((_, index) => !consumed.has(index)).join(' ');
    return {
      from: range?.from || EMPTY_CELL,
      to: range?.to || EMPTY_CELL,
      duration: experienceDuration(range),
      company: company || EMPTY_CELL,
      designation: designation || EMPTY_CELL,
      description
    };
  });
}

function experienceDurationMonths(entry) {
  const duration = String(entry.duration || '').trim();
  if (/^less than 1 month$/i.test(duration)) return 0;

  const years = duration.match(/(\d+(?:\.\d+)?)\s*(?:years?|yrs?)\b/i);
  const months = duration.match(/(\d+(?:\.\d+)?)\s*(?:months?|mos?)\b/i);
  if (years || months) {
    return Math.round((years ? Number(years[1]) * 12 : 0) + (months ? Number(months[1]) : 0));
  }

  const from = extractDateTokens(String(entry.from || ''))[0];
  const to = extractDateTokens(String(entry.to || ''))[0];
  if (!from || !to) return null;
  return Math.max(0, (to.year - from.year) * 12 + to.month - from.month);
}

function calculateExperienceYears(entries) {
  let totalMonths = 0;
  let hasDuration = false;
  for (const entry of entries) {
    const months = experienceDurationMonths(entry);
    if (months == null) continue;
    totalMonths += months;
    hasDuration = true;
  }
  return hasDuration ? Math.round((totalMonths / 12) * 10) / 10 : null;
}

function normalizeEducation(value) {
  const structured = Array.isArray(value)
    ? (value.some(entry => entry && typeof entry === 'object') ? value : null)
    : value?.entries || value?.education;
  if (Array.isArray(structured)) {
    return structured.map(entry => ({
      from: entry.from || entry.from_year || entry.start_date || entry.start_year || EMPTY_CELL,
      to: entry.to || entry.to_year || entry.end_date || entry.end_year || EMPTY_CELL,
      degree: entry.degree || entry.qualification || EMPTY_CELL,
      university: entry.university || entry.university_name || entry.institution || EMPTY_CELL,
      grade: entry.grade || entry.percentage || entry.gpa || EMPTY_CELL
    })).filter(entry => Object.values(entry).some(value => value && value !== EMPTY_CELL));
  }

  const lines = (Array.isArray(value) ? value : typeof value === 'string' ? value.split(/\r?\n/) : [])
    .map(line => String(line).trim()).filter(Boolean);
  if (!lines.length) return [];

  const groups = [];
  for (const line of lines) {
    const startsDegree = /\b(ph\.?d|doctorate|master|bachelor|b\.?sc|b\.?a\.?|m\.?sc|m\.?a\.?|associate|diploma|high school|matriculation)\b/i.test(line);
    const currentHasDegree = groups.length && groups[groups.length - 1].some(item =>
      /\b(ph\.?d|doctorate|master|bachelor|b\.?sc|b\.?a\.?|m\.?sc|m\.?a\.?|associate|diploma|high school|matriculation)\b/i.test(item));
    if (startsDegree && currentHasDegree) groups.push([]);
    if (!groups.length) groups.push([]);
    groups[groups.length - 1].push(line);
  }

  return groups.map(group => {
    const range = group.map(extractDateRange).find(Boolean);
    const gradeMatch = group.join(' ').match(/\b(?:grade|gpa|cgpa|percentage|score)\s*[:=-]?\s*([\w.%/+-]+)/i);
    const universityLine = group.find(line => /\b(university|college|institute|school)\b/i.test(line));
    const degreeLine = group.find(line => /\b(ph\.?d|doctorate|master|bachelor|b\.?sc|b\.?a\.?|m\.?sc|m\.?a\.?|associate|diploma|high school|matriculation)\b/i.test(line));
    const degree = degreeLine?.replace(range?.text || '', '').trim() ||
      (group.length === 1 && !universityLine ? group[0].replace(range?.text || '', '').trim() : '');
    const university = universityLine?.replace(range?.text || '', '').trim() || '';
    return {
      from: range?.from || EMPTY_CELL,
      to: range?.to || EMPTY_CELL,
      degree: degree || EMPTY_CELL,
      university: university || EMPTY_CELL,
      grade: gradeMatch?.[1] || EMPTY_CELL
    };
  }).filter(entry => Object.values(entry).some(value => value && value !== EMPTY_CELL));
}

function normalizeProjects(value) {
  if (Array.isArray(value) && value.some(project => project && typeof project === 'object')) {
    return value.filter(project => project && typeof project === 'object').map(project => {
      const description = project.description ?? project.project_description ?? '';
      return {
        name: String(project.name ?? project.project_name ?? project.projectName ?? '').trim(),
        techStack: String(project.tech_stack ?? project.techStack ?? project.technology_stack ?? '').trim(),
        description: Array.isArray(description) ? description.join('\n') : String(description).trim()
      };
    }).filter(project => project.name || project.techStack || project.description);
  }

  const lines = (Array.isArray(value) ? value : typeof value === 'string' ? value.split(/\r?\n/) : [])
    .map(line => String(line).trim()).filter(Boolean);
  const projects = [];
  let current = null;

  const startProject = name => {
    current = { name, techStack: '', description: [] };
    projects.push(current);
  };

  for (const line of lines) {
    const stack = line.match(/^(?:tech(?:nical|nology)?\s*stack|technologies(?:\s+used)?|tools?)\s*[:\-]\s*(.*)$/i);
    if (stack) {
      if (!current || current.description.length) startProject('');
      current.techStack = stack[1].trim();
      continue;
    }

    const bullet = line.match(/^[•*\-\u2022]\s*(.*)$/);
    if (bullet) {
      if (!current) startProject('');
      current.description.push(bullet[1].trim());
      continue;
    }

    if (!current) {
      startProject(line);
      continue;
    }

    if (current.description.length) {
      const lastIndex = current.description.length - 1;
      const previous = current.description[lastIndex];
      if (/^[a-z]/.test(line) || /[-,;:]$/.test(previous)) {
        current.description[lastIndex] = previous.endsWith('-')
          ? `${previous.slice(0, -1)}${line}`
          : `${previous} ${line}`;
        continue;
      }
      startProject(line);
      continue;
    }

    if (current.techStack) {
      current.description.push(line);
      continue;
    }

    current.name = `${current.name} ${line}`.trim();
  }

  return projects.filter(project => project.name || project.techStack || project.description.length)
    .map(project => ({ ...project, description: project.description.join('\n') }));
}

function ExperienceTable({ entries, totalExperienceYears }) {
  const calculatedExperienceYears = calculateExperienceYears(entries) ?? totalExperienceYears;
  return (
    <section className="profile-table-section">
      <h3>Experience details</h3>
      {entries.length ? <div className="profile-table-scroll"><table className="profile-table">
        <thead><tr><th>Sr. no.</th><th>From</th><th>To</th><th>Duration</th><th>Name of company</th><th>Designation</th></tr></thead>
        <tbody>{entries.map((entry, index) => <Fragment key={`${entry.company}-${index}`}>
          <tr>
            <td>{index + 1}</td><td>{entry.from}</td><td>{entry.to}</td><td>{entry.duration}</td>
            <td>{entry.company}</td><td>{entry.designation}</td>
          </tr>
          <tr className="profile-description-row"><td colSpan="6"><strong>Description:</strong> {entry.description || EMPTY_CELL}</td></tr>
        </Fragment>)}</tbody>
      </table></div> : <p className="empty-table">No experience details were extracted.</p>}
      <p className="total-experience">Total experience: <strong>{calculatedExperienceYears == null ? 'Not specified' : `${calculatedExperienceYears} years`}</strong></p>
    </section>
  );
}

function ProjectsTable({ entries }) {
  const projects = normalizeProjects(entries);
  return (
    <section className="profile-table-section">
      <h3>Projects</h3>
      {projects.length ? <div className="profile-table-scroll"><table className="profile-table">
        <thead><tr><th>Sr. no.</th><th>Project name</th><th>Tech stack</th></tr></thead>
        <tbody>{projects.map((project, index) => <Fragment key={`${project.name}-${index}`}>
          <tr>
            <td>{index + 1}</td>
            <td>{project.name || EMPTY_CELL}</td>
            <td>{project.techStack || EMPTY_CELL}</td>
          </tr>
          <tr className="profile-description-row">
            <td colSpan="3"><strong>Description:</strong><div className="project-description">
              {project.description || EMPTY_CELL}
            </div></td>
          </tr>
        </Fragment>)}</tbody>
      </table></div>
        : <p className="empty-table">No projects were extracted.</p>}
    </section>
  );
}

function TechnicalSkillsSection({ skills }) {
  const entries = Array.isArray(skills)
    ? [...new Set(skills.map(skill => String(skill).trim()).filter(Boolean))]
    : [];
  return (
    <section className="profile-table-section">
      <h3>Technical skills</h3>
      {entries.length
        ? <div className="skill-row">{entries.map(skill => <span key={skill}>{skill}</span>)}</div>
        : <p className="empty-table">No technical skills were extracted.</p>}
    </section>
  );
}

function EducationTable({ entries }) {
  return (
    <section className="profile-table-section">
      <h3>Education details</h3>
      {entries.length ? <div className="profile-table-scroll"><table className="profile-table">
        <thead><tr><th>From</th><th>To</th><th>Degree</th><th>University name</th><th>Grade / percentage</th></tr></thead>
        <tbody>{entries.map((entry, index) => <tr key={`${entry.degree}-${index}`}>
          <td>{entry.from}</td><td>{entry.to}</td><td>{entry.degree}</td><td>{entry.university}</td><td>{entry.grade}</td>
        </tr>)}</tbody>
      </table></div> : <p className="empty-table">No education details were extracted.</p>}
    </section>
  );
}

function CertificationsSection({ entries }) {
  const certifications = Array.isArray(entries)
    ? [...new Set(entries.map(entry => String(entry).replace(/^\s*[•*-]\s*/, '').trim()).filter(Boolean))]
    : [];
  return (
    <section className="profile-table-section">
      <h3>Certifications</h3>
      {certifications.length
        ? <ul>{certifications.map((certification, index) => <li key={`${certification}-${index}`}>{certification}</li>)}</ul>
        : <p className="empty-table">No certifications were extracted.</p>}
    </section>
  );
}

function AchievementsAwardsSection({ entries }) {
  const achievements = Array.isArray(entries)
    ? [...new Set(entries.map(entry => String(entry).replace(/^\s*[•*-]\s*/, '').trim()).filter(Boolean))]
    : [];
  return (
    <section className="profile-table-section">
      <h3>Achievements and Awards</h3>
      {achievements.length
        ? <ul>{achievements.map((achievement, index) => <li key={`${achievement}-${index}`}>{achievement}</li>)}</ul>
        : <p className="empty-table">No achievements or awards were extracted.</p>}
    </section>
  );
}

function App() {
  const [view, setView] = useState('jobs');
  const [jobs, setJobs] = useState([]);
  const [applications, setApplications] = useState([]);
  const [dashboard, setDashboard] = useState([]);
  const [dashboardStats, setDashboardStats] = useState(null);
  const [resume, setResume] = useState(null);
  const [selected, setSelected] = useState(null);
  const [auth, setAuth] = useState(() => JSON.parse(sessionStorage.getItem('cvview-auth') || 'null'));
  const [toast, setToast] = useState('');
  const [details, setDetails] = useState(null);
  const [dataUseConsent, setDataUseConsent] = useState(false);
  const [theme, setTheme] = useState(() => localStorage.getItem('cvview-theme') === 'dark' ? 'dark' : 'light');

  const headers = (json = false) => {
    const value = { ...(json ? { 'Content-Type': 'application/json' } : {}) };
    if (auth?.userid) value['X-User-ID'] = auth.userid;
    return value;
  };

  const notify = (message) => { setToast(message); setTimeout(() => setToast(''), 3500); };

  async function loadJobs() {
    const data = await fetch(`${API}/jobs`, { headers: headers() }).then(r => r.json());
    setJobs(Array.isArray(data) ? data : []);
  }

  async function loadPrivate() {
    if (!auth) return;
    const profile = await fetch(`${API}/users/me/details`, { headers: headers() })
      .then(r => r.ok ? r.json() : null);
    const [resumes, apps] = await Promise.all([
      fetch(`${API}/users/me/resume`, { headers: headers() }).then(r => r.ok ? r.json() : null),
      fetch(`${API}/users/me/applications`, { headers: headers() }).then(r => r.ok ? r.json() : []),
    ]);
    setResume(resumes);
    setApplications(apps);
    setDetails(profileWithResumeDetails(profile, resumes));
    setDataUseConsent(Boolean(profile?.data_use_consent));
    if (auth.role === 'admin' || auth.role === 'superadmin') {
      const options = { headers: headers() };
      const [scorecards, stats] = await Promise.all([
        fetch(`${API}/admin/dashboard`, options).then(r => r.ok ? r.json() : []),
        fetch(`${API}/admin/dashboard/stats`, options).then(r => r.ok ? r.json() : null),
      ]);
      setDashboard(Array.isArray(scorecards) ? scorecards : []);
      setDashboardStats(stats);
    }
  }

  useEffect(() => { loadJobs(); }, [auth]);
  useEffect(() => { loadPrivate(); }, [auth]);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem('cvview-theme', theme);
  }, [theme]);

  async function authenticate(mode, form) {
    const payload = Object.fromEntries(new FormData(form));
    const response = await fetch(`${API}/auth/${mode}`, {
      method: 'POST', headers: headers(true), body: JSON.stringify(payload)
    });
    if (!response.ok) throw new Error((await response.json()).detail || 'Authentication failed');
    const user = await response.json();
    sessionStorage.setItem('cvview-auth', JSON.stringify(user));
    setAuth(user);
  }

  function logout() {
    sessionStorage.removeItem('cvview-auth');
    setAuth(null); setResume(null); setApplications([]); setDetails(null);
    setDataUseConsent(false); setView('jobs');
  }

  async function openJob(job) {
    const detail = await fetch(`${API}/jobs/${job.job_id}`).then(r => r.json());
    setSelected(detail);
  }

  async function applyToJob(job) {
    if (!auth) { setView('auth'); notify('Sign in to apply'); return; }
    const form = new FormData();
    if (resume?.resume_id) form.set('resume_id', resume.resume_id);
    const response = await fetch(`${API}/jobs/${job.job_id}/apply?resume_id=${resume?.resume_id || ''}`, {
      method: 'POST', headers: headers(), body: resume?.resume_id ? undefined : form
    });
    if (!response.ok) throw new Error((await response.json()).detail || 'Application failed');
    await loadPrivate(); notify('Application submitted successfully');
  }

  async function uploadResume(event) {
    event.preventDefault();
    if (!dataUseConsent) throw new Error('Please consent to CVVIEW data use before storing a resume');
    const form = new FormData(event.currentTarget);
    form.set('data_use_consent', 'true');
    const response = await fetch(`${API}/resumes`, { method: 'POST', headers: headers(), body: form });
    if (!response.ok) throw new Error((await response.json()).detail || 'Resume upload failed');
    const uploadedResume = await response.json();
    setResume(uploadedResume);
    setDataUseConsent(true);
    await loadJobs();
    const profile = await fetch(`${API}/users/me/details`, { headers: headers() }).then(r => r.ok ? r.json() : null);
    setDetails(profileWithResumeDetails(profile, uploadedResume));
    notify('Resume saved and details filled automatically');
  }

  async function submitRating(event) {
    event.preventDefault();
    if (!auth) { notify('Sign in to leave a rating'); return; }
    const payload = Object.fromEntries(new FormData(event.currentTarget));
    payload.rating = Number(payload.rating);
    const response = await fetch(`${API}/jobs/${selected.job_id}/ratings`, {
      method: 'POST', headers: headers(true), body: JSON.stringify(payload)
    });
    if (response.ok) { openJob(selected); notify('Thank you for your feedback'); }
  }

  const currentUserExperienceYears = calculateExperienceYears(
    normalizeExperience(details?.job_experience_details)
  ) ?? details?.job_experience_details?.experience_years ?? resume?.experience_years;

  return (
    <div className="app">
      <header className="nav">
        <button className="brand" onClick={() => setView('jobs')}><span>CV</span> CVVIEW</button>
        <nav>
          <button className={view === 'jobs' ? 'active' : ''} onClick={() => setView('jobs')}>Explore jobs</button>
          {auth && <button className={view === 'resume' ? 'active' : ''} onClick={() => setView('resume')}>My resume</button>}
          {auth && <button className={view === 'applications' ? 'active' : ''} onClick={() => setView('applications')}>My applications</button>}
          {(auth?.role === 'admin' || auth?.role === 'superadmin') && <button className={view === 'admin' ? 'active' : ''} onClick={() => setView('admin')}>Admin</button>}
        </nav>
        <button
          className="outline theme-toggle"
          type="button"
          aria-label={`Switch to ${theme === 'light' ? 'dark' : 'light'} theme`}
          onClick={() => setTheme(current => current === 'light' ? 'dark' : 'light')}
        >{theme === 'light' ? '☾ Dark' : '☀ Light'}</button>
        {auth ? <button className="outline" onClick={logout}>Sign out</button> : <button className="primary" onClick={() => setView('auth')}>Sign in</button>}
      </header>

      {toast && <div className="toast">{toast}</div>}

      {view === 'jobs' && <main>
        <section className="hero">
          <div>
            <p className="eyebrow">AI-powered career discovery</p>
            <h1>Build the career you<br/><em>deserve.</em></h1>
            <p>Explore curated technology roles and receive transparent, explainable resume match scores.</p>
          </div>
          <div className="hero-card"><strong>{jobs.length}</strong><span>Open opportunities</span></div>
        </section>
        <section className="toolbar"><h2>Top opportunities</h2><span>{jobs.length} jobs available</span></section>
        <section className="job-grid">
          {jobs.map((job, index) => <article className="job-card" key={job.job_id}>
            <div className="job-top"><span className={`logo logo-${index % 5}`}>{job.title.split(' ').map(w => w[0]).slice(0,2).join('')}</span><span className="match-score">Match {job.match_score ?? 0}%</span><span className="tag">Premium</span></div>
            <h3>{job.title}</h3><p>{job.description}</p>
            <div className="job-experience"><span>Required experience</span><strong>{job.required_experience_years == null ? 'Not specified' : `${job.required_experience_years}+ years`}</strong></div>
            <div className="meta"><span>Expires {new Date(job.expiry_date).toLocaleDateString()}</span><span>Full-time</span></div>
            <button onClick={() => openJob(job)}>View & apply <b>→</b></button>
          </article>)}
        </section>
      </main>}

      {view === 'auth' && <main className="narrow"><Auth onSubmit={authenticate} notify={notify} onDone={() => setView('jobs')} /></main>}

      {view === 'resume' && <main className="narrow"><section className="panel">
        <p className="eyebrow">Career profile</p><h1>Your reusable resume</h1>
        {resume ? <div className="resume-summary"><span className="check">✓</span><div><h3>{resume.filename}</h3><p>{resume.extracted_name || 'Name detected from resume'} · {resume.experience_years || 0} years experience</p><div className="skill-row">{resume.skills?.slice(0,10).map(skill => <span key={skill}>{skill}</span>)}</div></div></div> : <p>No resume stored yet. Upload one below and it will be reused for every application.</p>}
        <section className="data-use-consent" aria-labelledby="data-use-consent-heading">
          <h3 id="data-use-consent-heading">Data use consent</h3>
          <p>CVVIEW will store and process your resume and profile details to build your career profile, evaluate job matches, and support applications.</p>
          <label className="consent-checkbox">
            <input type="checkbox" checked={dataUseConsent} onChange={event => setDataUseConsent(event.target.checked)}/>
            <span>I consent to CVVIEW using my data for these purposes.</span>
          </label>
        </section>
        <form onSubmit={async e => { e.preventDefault(); try { await uploadResume(e); } catch (error) { notify(error.message); } }} className="upload">
          <label><input type="file" name="file" accept=".pdf,.docx,.txt,.md" required/><span>Choose resume</span></label><button className="primary" disabled={!dataUseConsent}>Store resume</button>
        </form>
        {details && <form key={JSON.stringify(details)} className="profile-form" onSubmit={async e => {
          e.preventDefault();
          if (!dataUseConsent) { notify('Please consent to CVVIEW data use before saving details'); return; }
          const form = new FormData(e.currentTarget);
          const payload = {
            name: form.get('name') || null, middlename: form.get('middlename') || null,
            surname: form.get('surname') || null, address: form.get('address') || null,
            email: form.get('email') || null, phone: form.get('phone') || null,
            job_experience_details: details.job_experience_details || {},
            education_details: details.education_details || [],
            skills: details.skills || [], summary: form.get('summary') || null,
            data_use_consent: true
          };
          const response = await fetch(`${API}/users/me/details`, { method: 'PUT', headers: headers(true), body: JSON.stringify(payload) });
          if (!response.ok) throw new Error((await response.json()).detail || 'Could not save profile');
          setDetails(profileWithResumeDetails(await response.json(), resume)); notify('Profile details saved');
        }}>
          <h3>Auto-filled personal details</h3>
          <div className="profile-grid">
            <label>Name<input name="name" defaultValue={details.name || ''}/></label>
            <label>Middle name<input name="middlename" defaultValue={details.middlename || ''}/></label>
            <label>Surname<input name="surname" defaultValue={details.surname || ''}/></label>
            <label>Email<input name="email" type="email" defaultValue={details.email || ''}/></label>
            <label>Phone<input name="phone" defaultValue={details.phone || ''}/></label>
            <label>Address<input name="address" defaultValue={details.address || ''}/></label>
          </div>
          <label>Professional summary<textarea className="professional-summary" name="summary" rows={Math.min(40, Math.max(10, Math.ceil((details.summary || '').length / 100)))} defaultValue={details.summary || ''}/></label>
          <ExperienceTable
            entries={normalizeExperience(details.job_experience_details)}
            totalExperienceYears={details.job_experience_details?.experience_years ?? resume?.experience_years}
          />
          <ProjectsTable entries={details.job_experience_details?.projects} />
          <TechnicalSkillsSection skills={details.skills} />
          <EducationTable entries={normalizeEducation(details.education_details)} />
          <CertificationsSection entries={details.certifications} />
          <AchievementsAwardsSection entries={details.achievements_and_awards} />
          <button className="primary" disabled={!dataUseConsent}>Save details</button>
        </form>}
      </section></main>}

      {view === 'applications' && <main className="narrow"><section className="panel"><p className="eyebrow">Application tracker</p><h1>My applications</h1>
        {applications.length === 0 ? <p>You have not applied to a job yet.</p> : <div className="application-list">{applications.map(app => {
          const result = app.result || {};
          const userExperienceYears = app.user_experience_years ?? result.experience_years ?? currentUserExperienceYears;
          const experienceComparison = userExperienceYears == null || app.required_experience_years == null
            ? ''
            : userExperienceYears < app.required_experience_years ? 'experience-below' : 'experience-meets';
          const skillGroups = [
            ['Resume skills', result.skills],
            ['Matched skills', result.matched_skills],
            ['Missing skills', result.missing_skills],
          ];
          return <article className="application-card" key={app.application_id}>
            <header className="application-card-header">
              <div>
                <h2>{app.job_title || `Job ${app.job_id.slice(0, 8)}`}</h2>
                {app.job_description && <p className="application-job-description">{app.job_description}</p>}
                <small>Applied {new Date(app.applied_at).toLocaleDateString()}</small>
              </div>
              <span className={`status ${app.status}`}>{app.status}</span>
            </header>
            <div className="application-overview">
              <div><small>Match score</small><strong>{result.match_score ?? 0}%</strong></div>
              <div className={experienceComparison}><small>Your experience</small><strong>{userExperienceYears == null ? 'Not specified' : `${userExperienceYears} years`}</strong></div>
              <div><small>Required experience</small><strong>{app.required_experience_years == null ? 'Not specified' : `${app.required_experience_years}+ years`}</strong></div>
            </div>
            {result.summary && <p className="application-summary">{result.summary}</p>}
            <div className="application-skills">
              {skillGroups.map(([label, skills]) => Array.isArray(skills) && skills.length > 0 && <section className="application-skill-group" key={label}>
                <h3>{label}</h3>
                <div className="skill-row">{skills.map(skill => <span key={skill}>{skill}</span>)}</div>
              </section>)}
            </div>
            {Array.isArray(result.interview_questions) && result.interview_questions.length > 0 && <details className="application-questions">
              <summary>Interview questions</summary>
              <ol>{result.interview_questions.map((question, index) => <li key={`${index}-${question}`}>{question}</li>)}</ol>
            </details>}
          </article>;
        })}</div>}
      </section></main>}

      {view === 'admin' && <main className="narrow"><section className="panel"><p className="eyebrow">Recruitment analytics</p><h1>Admin dashboard</h1>
        {dashboardStats && <div className="totals-grid">
          <article className="total-card"><strong>{dashboardStats.total_users}</strong><span>Registered users</span></article>
          <article className="total-card"><strong>{dashboardStats.total_jobs}</strong><span>Total jobs</span></article>
          <article className="total-card"><strong>{dashboardStats.total_resumes}</strong><span>Total resumes</span></article>
          <article className="total-card"><strong>{dashboardStats.total_applications}</strong><span>Total applications</span></article>
        </div>}
        <div className="score-grid">{dashboard.map(card => <article className="score-card" key={card.job_id}><h3>{card.title}</h3><span>Expires {new Date(card.expiry_date).toLocaleDateString()}</span><div><b>{card.total_applied}</b><small>Applied</small></div><div><b>{card.total_offered}</b><small>Offered</small></div><div><b>{card.total_rejected}</b><small>Rejected</small></div><div><b>{card.total_pending}</b><small>Pending</small></div></article>)}</div>
      </section></main>}

      {selected && <div className="modal" onMouseDown={e => e.target === e.currentTarget && setSelected(null)}><article className="detail">
        <button className="close" onClick={() => setSelected(null)}>×</button><p className="eyebrow">Job details</p><h2>{selected.title}</h2>
        <p className="description">{selected.description}</p><div className="detail-meta"><span>Expires {new Date(selected.expiry_date).toLocaleDateString()}</span><span>{selected.rating_count} ratings · {selected.average_rating}/5</span></div>
        <button className="primary apply" onClick={async () => { try { await applyToJob(selected); } catch (e) { notify(e.message); } }}>Apply with stored resume</button>
        <hr/><h3>Candidate feedback</h3>
        <form onSubmit={submitRating} className="rating"><select name="rating" aria-label="Rating" defaultValue="5"><option value="5">★★★★★</option><option value="4">★★★★</option><option value="3">★★★</option><option value="2">★★</option><option value="1">★</option></select><textarea name="comment" minLength="2" required placeholder="Share a comment..."></textarea><button className="outline">Submit</button></form>
        <div className="comments">{selected.ratings?.map(r => <div key={r.rating_id}><b>{'★'.repeat(r.rating)}</b><p>{r.comment}</p></div>)}</div>
      </article></div>}
    </div>
  );
}

function Auth({ onSubmit, notify, onDone }) {
  const [mode, setMode] = useState('login');
  async function submit(event) {
    event.preventDefault();
    try { await onSubmit(mode, event.currentTarget); notify(mode === 'login' ? 'Welcome back' : 'Account created'); onDone(); }
    catch (error) { notify(error.message); }
  }
  return <section className="panel auth-panel"><p className="eyebrow">Welcome to CVVIEW</p><h1>{mode === 'login' ? 'Sign in' : 'Create account'}</h1>
    <div className="auth-switch"><button className={mode === 'login' ? 'active' : ''} onClick={() => setMode('login')}>Sign in</button><button className={mode === 'register' ? 'active' : ''} onClick={() => setMode('register')}>Register</button></div>
    <form onSubmit={submit} className="auth-form"><label>Email<input type="email" name="email" required placeholder="you@example.com"/></label><label>Password<input type="password" name="password" minLength="6" required placeholder="Minimum 6 characters"/></label><button className="primary">{mode === 'login' ? 'Continue' : 'Create account'}</button></form>
  </section>;
}

export default App;
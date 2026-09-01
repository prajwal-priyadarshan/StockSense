import React, { useId, useMemo } from 'react';

function buildPath(values, width, height) {
  if (!values.length) return '';

  const min = Math.min(...values);
  const max = Math.max(...values);
  const range = max - min || 1;
  const stepX = values.length > 1 ? width / (values.length - 1) : width;

  return values
    .map((value, index) => {
      const x = index * stepX;
      const y = height - ((value - min) / range) * height;
      return `${index === 0 ? 'M' : 'L'} ${x.toFixed(2)} ${y.toFixed(2)}`;
    })
    .join(' ');
}

export function Sparkline({ values = [], className = '', stroke = '#6b7c98' }) {
  const path = useMemo(() => buildPath(values, 120, 42), [values]);
  // A hardcoded gradient id collides when more than one <Sparkline> renders
  // on the same page (e.g. the landing page's compact and large previews) —
  // browsers resolve a #url(fragment) reference to the first matching id, so
  // every instance after the first would silently borrow the wrong gradient.
  const gradientId = useId();

  return (
    <svg viewBox="0 0 120 42" className={className} aria-hidden="true">
      <defs>
        <linearGradient id={gradientId} x1="0" x2="0" y1="0" y2="1">
          <stop offset="0%" stopColor={stroke} stopOpacity="0.35" />
          <stop offset="100%" stopColor={stroke} stopOpacity="0.02" />
        </linearGradient>
      </defs>
      <path d={`${path} L 120 42 L 0 42 Z`} fill={`url(#${gradientId})`} />
      <path d={path} fill="none" stroke={stroke} strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

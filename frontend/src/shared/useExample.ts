import {useEffect, useState} from 'react';
import {EXAMPLES, type Analysis} from './mindtrace';

type Key = 'crisis' | 'stress';
/** A saved real result is shown only when the URL asks for one: ?example=crisis|stress or #crisis|#stress. */
function currentKey(): Key | null {
  const q = new URLSearchParams(window.location.search).get('example');
  const h = window.location.hash.replace('#', '');
  const k = q ?? h;
  return k === 'crisis' || k === 'stress' ? k : null;
}

/** The result to show: null on a plain visit until a real check-in arrives. */
export function useExample(): [Analysis | null, (a: Analysis) => void] {
  const [result, setResult] = useState<Analysis | null>(() => {
    const k = currentKey();
    return k ? EXAMPLES[k] : null;
  });
  useEffect(() => {
    const onHash = () => {
      const k = currentKey();
      if (k) setResult(EXAMPLES[k]);
    };
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);
  return [result, setResult];
}

/** True in published static copies, which cannot reach the local API. */
export const IS_STATIC = import.meta.env.VITE_STATIC === '1';

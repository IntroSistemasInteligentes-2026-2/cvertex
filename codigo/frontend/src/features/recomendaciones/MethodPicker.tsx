import { FormControl, FormControlLabel, FormHelperText, FormLabel, Radio, RadioGroup } from '@mui/material';
import { useEffect, useId, useRef } from 'react';
import { METHODS, type RecommendationMethod } from '../../shared/api/recommendations';

const methods = Object.keys(METHODS) as RecommendationMethod[];

interface MethodPickerProps {
  value: RecommendationMethod;
  onChange: (method: RecommendationMethod) => void;
  disabled?: boolean;
}

export function MethodPicker({ value, onChange, disabled }: MethodPickerProps) {
  const id = useId();
  const group = useRef<HTMLDivElement>(null);
  const restoreFocus = useRef(false);

  useEffect(() => {
    if (!disabled && restoreFocus.current) {
      restoreFocus.current = false;
      if (document.activeElement === document.body) group.current?.querySelector<HTMLInputElement>('input:checked')?.focus();
    }
  }, [disabled, value]);

  return (
    <FormControl component="fieldset" disabled={disabled} className="method-picker">
      <FormLabel component="legend" id={id}>Método de recomendación</FormLabel>
      <RadioGroup
        ref={group}
        name={id}
        value={value}
        aria-labelledby={id}
        aria-describedby={`${id}-help`}
        onChange={(_, selected) => {
          const method = methods.find((entry) => entry === selected);
          if (method) {
            restoreFocus.current = true;
            onChange(method);
          }
        }}
      >
        {methods.map((method) => (
          <FormControlLabel
            key={method}
            value={method}
            control={<Radio size="small" />}
            label={METHODS[method].label}
            className="method-option"
            data-selected={value === method}
          />
        ))}
      </RadioGroup>
      <FormHelperText id={`${id}-help`}>{METHODS[value].description}</FormHelperText>
    </FormControl>
  );
}

const similarityFormat = new Intl.NumberFormat('es-CO', {
  minimumFractionDigits: 3,
  maximumFractionDigits: 3,
});

export function SimilarityScore({ label, score }: { label: string; score: number }) {
  return (
    <div className="recommendation-score">
      <span>{label}</span><strong>{similarityFormat.format(score)}</strong>
    </div>
  );
}

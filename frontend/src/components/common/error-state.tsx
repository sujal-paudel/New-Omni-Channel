export function ErrorState({ message }: { message: string }) {
  return <div role="alert">{message}</div>;
}

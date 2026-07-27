export default function Page() {
  return (
    <div className="p-8 max-w-xl">
      <h1 className="text-3xl font-bold">Сценарии</h1>
      <p className="mt-4 text-muted-foreground text-sm leading-relaxed">
        Сценарии привязаны к тренду. Открой карточку в{" "}
        <a href="/trends" className="underline text-primary">
          Тренд-радар
        </a>
        , затем блок «Сценарии» под viral analysis.
      </p>
    </div>
  );
}

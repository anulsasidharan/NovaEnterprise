export default function HomePage() {
  return (
    <div className="text-center py-16">
      <h1 className="text-4xl font-bold text-indigo-700 mb-4">NovaEnterprise Research Platform</h1>
      <p className="text-lg text-gray-600 mb-8">Ask questions. Get cited, verified answers.</p>
      <a href="/search" className="bg-indigo-600 text-white px-6 py-3 rounded-lg hover:bg-indigo-700">
        Start Research →
      </a>
    </div>
  );
}

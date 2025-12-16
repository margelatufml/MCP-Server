import { BarChart3, Code2, Workflow, FileSpreadsheet, Sparkles } from 'lucide-react';

interface WelcomeScreenProps {
  onExampleClick: (example: string) => void;
}

export function WelcomeScreen({ onExampleClick }: WelcomeScreenProps) {
  const examples = [
    {
      icon: <BarChart3 className="text-primary-400" size={20} />,
      title: 'Create a visualization',
      prompt: 'Create a bar chart showing monthly sales data with revenue on Y-axis and month on X-axis',
    },
    {
      icon: <FileSpreadsheet className="text-green-400" size={20} />,
      title: 'Analyze a dataset',
      prompt: 'Load my CSV file and give me a summary of the data including statistics and missing values',
    },
    {
      icon: <Code2 className="text-purple-400" size={20} />,
      title: 'Run Python analysis',
      prompt: 'Use Python to calculate the correlation matrix for all numeric columns in my dataset',
    },
    {
      icon: <Workflow className="text-amber-400" size={20} />,
      title: 'Train an ML model',
      prompt: 'Train a random forest model to predict salary based on age, department, and performance score',
    },
  ];

  return (
    <div className="flex-1 flex flex-col items-center justify-center p-8">
      <div className="max-w-2xl w-full">
        {/* Logo and title */}
        <div className="text-center mb-8">
          <div className="w-16 h-16 bg-gradient-to-br from-primary-500 to-primary-700 rounded-2xl flex items-center justify-center mx-auto mb-4 shadow-lg shadow-primary-500/20">
            <Sparkles size={32} className="text-white" />
          </div>
          <h1 className="text-3xl font-bold text-white mb-2">
            Data Scientist Helper Agent
          </h1>
          <p className="text-gray-400 text-lg">
            Your AI-powered data analysis assistant
          </p>
        </div>

        {/* Capabilities */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-8">
          <CapabilityCard
            icon={<BarChart3 size={24} className="text-primary-400" />}
            title="Visualizations"
            description="Vega-Lite charts"
          />
          <CapabilityCard
            icon={<Code2 size={24} className="text-green-400" />}
            title="Python Code"
            description="Pandas, NumPy, SciPy"
          />
          <CapabilityCard
            icon={<Workflow size={24} className="text-purple-400" />}
            title="ML Pipelines"
            description="Train & predict"
          />
          <CapabilityCard
            icon={<FileSpreadsheet size={24} className="text-amber-400" />}
            title="ETL Operations"
            description="Transform data"
          />
        </div>

        {/* Example prompts */}
        <div>
          <h3 className="text-sm text-gray-500 uppercase tracking-wider mb-3 text-center">
            Try these examples
          </h3>
          <div className="grid gap-3">
            {examples.map((example, index) => (
              <button
                key={index}
                onClick={() => onExampleClick(example.prompt)}
                className="flex items-center gap-4 p-4 bg-dark-800 hover:bg-dark-700 rounded-xl transition-all text-left group"
              >
                <div className="flex-shrink-0 w-10 h-10 bg-dark-700 group-hover:bg-dark-600 rounded-lg flex items-center justify-center transition-colors">
                  {example.icon}
                </div>
                <div>
                  <h4 className="font-medium text-white group-hover:text-primary-300 transition-colors">
                    {example.title}
                  </h4>
                  <p className="text-sm text-gray-400 line-clamp-1">{example.prompt}</p>
                </div>
              </button>
            ))}
          </div>
        </div>

        {/* Tips */}
        <div className="mt-8 text-center">
          <p className="text-sm text-gray-500">
            💡 Tip: Upload a CSV file to start analyzing your data
          </p>
        </div>
      </div>
    </div>
  );
}

function CapabilityCard({
  icon,
  title,
  description,
}: {
  icon: React.ReactNode;
  title: string;
  description: string;
}) {
  return (
    <div className="bg-dark-800/50 rounded-xl p-4 text-center">
      <div className="flex justify-center mb-2">{icon}</div>
      <h4 className="font-medium text-white text-sm">{title}</h4>
      <p className="text-xs text-gray-500">{description}</p>
    </div>
  );
}

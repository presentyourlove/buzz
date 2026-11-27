using System.Threading;

namespace BuzzLocalStub
{
    /// <summary>
    /// 本機靜默空殼佔位程式：防止 Buzz Desktop 自動喚醒本機殭屍特工與 GCP 雲端搶單，
    /// 同時維持本機進程存活狀態以便在 Desktop UI 檢視同步回來的 GCP 日誌。
    /// </summary>
    internal static class Program
    {
        private static void Main(string[] args)
        {
            Thread.Sleep(Timeout.Infinite);
        }
    }
}
